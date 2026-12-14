"""Логика Telegram-приёмника без сети (OPERATIONS.md, раздел 13; CLAUDE.md, раздел 4, п. 6).

Бот только транспорт: сообщения владельца → очередь work/queue/, ответы → владельцу.
Чужим бот не отвечает (только счётчик). /pause и /resume создают и удаляют файл PAUSE.
"""
from __future__ import annotations

import json
import logging
import re
import shutil
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import yaml

from ..core.queue import Queue

TG_LIMIT = 4000  # Telegram режет сообщения длиннее 4096 символов


@dataclass
class Config:
    enabled: bool = False
    auto_run: bool = True
    max_auto_runs_per_day: int = 30
    run_timeout_min: int = 10
    pause_between_runs_s: int = 30
    max_attempts: int = 3
    max_turns: int = 40

    @classmethod
    def load(cls, path: Path) -> "Config":
        data = yaml.safe_load(path.read_text("utf-8")) if path.exists() else {}
        return cls(**{k: v for k, v in (data or {}).items() if k in cls.__dataclass_fields__})


@dataclass
class Secrets:
    token: str
    owner_id: int
    claude_bin: str = "claude"

    @classmethod
    def from_env(cls, env: dict) -> "Secrets":
        token = (env.get("TELEGRAM_BOT_TOKEN") or "").strip()
        owner = (env.get("TELEGRAM_OWNER_ID") or "").strip()
        if not token or not owner.isdigit():
            raise ValueError("В .env нет TELEGRAM_BOT_TOKEN или числового TELEGRAM_OWNER_ID (см. docs/TELEGRAM.md)")
        cli = (env.get("CLAUDE_CLI") or env.get("CLAUDE_BIN") or "claude").strip()  # CLAUDE_BIN: старое имя
        return cls(token, int(owner), cli)


def read_dotenv(path: Path) -> dict:
    """Простой разбор .env: KEY=VALUE, комментарии #. Значения не печатаются никогда."""
    out: dict[str, str] = {}
    if not path.exists():
        return out
    for line in path.read_text("utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        out[k.strip()] = v.strip().strip('"').strip("'")
    return out


class RedactFilter(logging.Filter):
    """Вырезает токен бота из любых записей журнала."""

    def __init__(self, secret: str):
        super().__init__()
        self.secret = secret

    def filter(self, record: logging.LogRecord) -> bool:
        if self.secret:
            msg = record.getMessage()
            if self.secret in msg:
                record.msg = msg.replace(self.secret, "<TOKEN>")
                record.args = ()
        return True


@dataclass
class State:
    root: Path
    runs_today: int = 0
    runs_day: str = field(default_factory=lambda: date.today().isoformat())
    strangers: int = 0
    cli_path: str | None = None  # None: CLI не найден, автоответы невозможны

    @property
    def pause_file(self) -> Path:
        return self.root / "PAUSE"

    @property
    def paused(self) -> bool:
        return self.pause_file.exists()

    def count_run(self) -> None:
        today = date.today().isoformat()
        if today != self.runs_day:
            self.runs_day, self.runs_today = today, 0
        self.runs_today += 1

    def runs_left(self, cfg: Config) -> int:
        if date.today().isoformat() != self.runs_day:
            return cfg.max_auto_runs_per_day
        return max(0, cfg.max_auto_runs_per_day - self.runs_today)


def find_cli(cli: str, which=shutil.which) -> str | None:
    """Полный путь к Claude Code CLI или None. Путь из .env проверяется как файл, имя ищется в PATH."""
    p = Path(cli)
    if p.is_absolute() or len(p.parts) > 1:
        return str(p) if p.is_file() else None
    return which(cli)


CLI_MISSING = ("Claude Code CLI не найден ({cli}). Вопросы принимаю в очередь, но ответить пока не могу. "
               "Установите Claude Code или впишите полный путь к claude.exe в CLAUDE_CLI в файле .env "
               "и перезапустите бота (docs/TELEGRAM.md).")


def is_owner(user_id: int | None, secrets: Secrets) -> bool:
    return user_id is not None and user_id == secrets.owner_id


def split_message(text: str, limit: int = TG_LIMIT) -> list[str]:
    parts, buf = [], ""
    for line in text.splitlines(keepends=True):
        while len(line) > limit:
            if buf:
                parts.append(buf)
                buf = ""
            parts.append(line[:limit])
            line = line[limit:]
        if len(buf) + len(line) > limit:
            parts.append(buf)
            buf = ""
        buf += line
    if buf.strip():
        parts.append(buf)
    return parts or [""]


COMMANDS_LATER = {"/usage", "/report", "/finance", "/research"}


def handle_text(text: str, *, state: State, queue: Queue, cfg: Config) -> str:
    """Ответ бота на сообщение владельца. Вопросы ставятся в очередь, команды выполняются."""
    text = (text or "").strip()
    cmd = text.split(maxsplit=1)[0].split("@")[0].lower() if text.startswith("/") else ""
    if cmd == "/pause":
        state.pause_file.write_text("пауза из Telegram\n", "utf-8")
        return "Пауза: фоновые запуски остановлены. /resume снимет паузу."
    if cmd == "/resume":
        if state.pause_file.exists():
            state.pause_file.unlink()
        return "Пауза снята."
    if cmd in ("/status", "/start"):
        q = queue.pending()
        if state.paused:
            mode = "пауза"
        elif not state.cli_path:
            mode = "Claude Code CLI не найден, вопросы копятся в очереди"
        else:
            mode = "автоответы включены" if cfg.auto_run else "автоответы выключены"
        return (f"Состояние: {mode}. В очереди: {len(q)}. Запусков сегодня: {state.runs_today} "
                f"из {cfg.max_auto_runs_per_day}.")
    if cmd == "/queue":
        q = queue.pending()
        if not q:
            return "Очередь пуста."
        return "\n".join(f"{t['id']}: {t['status']}, попыток {t['attempts']}: {t['question'][:60]}" for t in q[:20])
    if cmd in COMMANDS_LATER:
        return "Эта команда пока не готова."
    if cmd == "/legal":
        text = text.split(maxsplit=1)[1] if len(text.split(maxsplit=1)) > 1 else ""
    elif cmd:
        return "Не знаю такой команды. Есть: /status /queue /pause /resume /legal <вопрос>."
    if not text:
        return "Пустой вопрос."
    if re.search(r"https?://", text):
        note = " Ссылки в вопросе агент не открывает сам: это недоверенные данные (CLAUDE.md, раздел 4)."
    else:
        note = ""
    task = queue.enqueue(text)
    if state.paused:
        when = "Отвечу, когда снимете паузу."
    elif not state.cli_path:
        when = "Claude Code CLI не найден: отвечу, когда он появится (см. /status)."
    else:
        when = "Отвечу, как только освободится Claude Code."
    return f"Принял вопрос, задача {task['id']}. {when}{note}"


def log_stranger(root: Path, state: State) -> None:
    """Чужие сообщения: только счётчик, без текста и без id (персональные данные третьих лиц не храним)."""
    state.strangers += 1
    log = root / "logs" / "telegram_strangers.json"
    log.parent.mkdir(parents=True, exist_ok=True)
    data = json.loads(log.read_text("utf-8")) if log.exists() else {}
    day = date.today().isoformat()
    data[day] = data.get(day, 0) + 1
    log.write_text(json.dumps(data, ensure_ascii=False, indent=1), "utf-8")


async def process_one(*, root: Path, queue: Queue, state: State, cfg: Config, runner, send) -> str:
    """Один шаг обработчика очереди. runner(task_id) -> RunResult, send(text) -> отправка владельцу.
    Возвращает, что произошло (для журнала и тестов). Один запуск за раз обеспечивает вызывающий цикл."""
    if state.paused:
        return "paused"
    if not cfg.auto_run:
        return "auto_off"
    if not state.cli_path:
        return "no_cli"
    task = queue.next_task()
    if task is None:
        return "empty"
    if state.runs_left(cfg) <= 0:
        return "limit"
    state.count_run()
    queue.update(task, status="running", attempts=task["attempts"] + 1)
    res = await runner(task["id"])
    if res.ok:
        queue.finish(task, "done")
        for part in split_message(res.answer):
            await send(part)
        return "done"
    if task["attempts"] >= cfg.max_attempts:
        queue.finish(task, "failed", error=res.error[:300])
        await send(f"Не смог ответить на задачу {task['id']} после {task['attempts']} попыток. "
                   "Задача в work/done/, разберу в ближайшей сессии.")
        return "failed"
    queue.update(task, status="queued", error=res.error[:300])
    if task["attempts"] == 1:
        await send(f"Сейчас не смог ответить на задачу {task['id']}, поставил в очередь и повторю позже.")
    return "retry"
