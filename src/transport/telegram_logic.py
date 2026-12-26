"""Логика Telegram-приёмника без сети (OPERATIONS.md, раздел 13; CLAUDE.md, раздел 4, п. 6).

Бот только транспорт: сообщения владельца → очередь work/queue/, ответы → владельцу.
Отвечает только разрешённым аккаунтам (владелец разрешил два, привязка по имени при первом /start),
чужим не отвечает (только счётчик). /pause и /resume создают и удаляют файл PAUSE.
"""
from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

import yaml

from ..core.llm.session_backend import find_cli  # noqa: F401  (переехал в core/llm)
from ..core.queue import Queue
from .webapp import echo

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
    webapp_url: str = ""
    cloud_relay: bool = False  # ответы в мини-приложении через Telegram Serverless (docs/SERVERLESS.md)
    cloud_poll_s: int = 20  # адрес мини-приложения (только https), пусто: кнопки приложения нет

    @property
    def webapp(self) -> str | None:
        url = (self.webapp_url or "").strip()
        return url if url.startswith("https://") else None

    @classmethod
    def load(cls, path: Path) -> "Config":
        data = yaml.safe_load(path.read_text("utf-8")) if path.exists() else {}
        return cls(**{k: v for k, v in (data or {}).items() if k in cls.__dataclass_fields__})


@dataclass
class Secrets:
    token: str
    owner_id: int | None = None
    claude_bin: str = "claude"
    allowed_usernames: list[str] = field(default_factory=list)  # без @, в нижнем регистре
    paired: dict[str, int] = field(default_factory=dict)  # имя → числовой id (привязка один раз)

    @classmethod
    def from_env(cls, env: dict) -> "Secrets":
        token = (env.get("TELEGRAM_BOT_TOKEN") or "").strip()
        owner = (env.get("TELEGRAM_OWNER_ID") or "").strip()
        names = [_norm_name(n) for n in (env.get("TELEGRAM_ALLOWED_USERNAMES") or "").split(",") if _norm_name(n)]
        paired = parse_paired(env.get("TELEGRAM_ALLOWED_IDS") or "")
        if not token or not (owner.isdigit() or names or paired):
            raise ValueError("В .env нет TELEGRAM_BOT_TOKEN или разрешённых аккаунтов: TELEGRAM_OWNER_ID "
                             "либо TELEGRAM_ALLOWED_USERNAMES (см. docs/TELEGRAM.md)")
        cli = (env.get("CLAUDE_CLI") or env.get("CLAUDE_BIN") or "claude").strip()  # CLAUDE_BIN: старое имя
        return cls(token, int(owner) if owner.isdigit() else None, cli, names, paired)

    @property
    def allowed_ids(self) -> set[int]:
        ids = set(self.paired.values())
        if self.owner_id is not None:
            ids.add(self.owner_id)
        return ids


def _norm_name(name: str | None) -> str:
    return (name or "").strip().lstrip("@").lower()


def parse_paired(raw: str) -> dict[str, int]:
    """TELEGRAM_ALLOWED_IDS: «имя:id,имя:id». Запись без имени (просто id) хранится под ключом «#id»."""
    out: dict[str, int] = {}
    for item in raw.split(","):
        item = item.strip()
        if not item:
            continue
        name, _, num = item.rpartition(":")
        if num.isdigit():
            out[_norm_name(name) or f"#{num}"] = int(num)
    return out


def format_paired(paired: dict[str, int]) -> str:
    return ",".join(f"{n}:{i}" if not n.startswith("#") else str(i) for n, i in paired.items())


def authorize(secrets: Secrets, *, user_id: int | None, username: str | None, chat_id: int | None,
              text: str) -> str:
    """Кто пишет: «allowed» (id уже разрешён), «pair» (первый /start от разрешённого имени), «stranger».

    Только личный чат (chat_id == user_id). После привязки проверяется только id: смена имени
    не отнимает доступ, а новый владелец старого имени не получает его, потому что имя привязывается один раз.
    """
    if user_id is None or chat_id != user_id:
        return "stranger"
    if user_id in secrets.allowed_ids:
        return "allowed"
    name = _norm_name(username)
    first = (text or "").strip().split(maxsplit=1)[:1]
    is_start = bool(first) and first[0].split("@")[0].lower() == "/start"
    if is_start and name and name in secrets.allowed_usernames and name not in secrets.paired:
        return "pair"
    return "stranger"


def pair(secrets: Secrets, *, user_id: int, username: str, env_path: Path) -> None:
    """Записывает привязку в память и в .env (TELEGRAM_ALLOWED_IDS). Значения не печатаются."""
    name = _norm_name(username)
    if name in secrets.paired or user_id in secrets.allowed_ids:
        return
    secrets.paired[name] = user_id
    update_dotenv(env_path, "TELEGRAM_ALLOWED_IDS", format_paired(secrets.paired))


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


def update_dotenv(path: Path, key: str, value: str) -> None:
    """Меняет или добавляет одну строку KEY=VALUE, остальные строки не трогает. Запись атомарная."""
    lines = path.read_text("utf-8").splitlines() if path.exists() else []
    out, done = [], False
    for line in lines:
        st = line.strip()
        if not done and not st.startswith("#") and st.split("=", 1)[0].strip() == key:
            out.append(f"{key}={value}")
            done = True
        else:
            out.append(line)
    if not done:
        out.append(f"{key}={value}")
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text("\n".join(out) + "\n", "utf-8")
    os.replace(tmp, path)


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
    cli_path: str | None = None  # None: бэкенд core/llm недоступен (в режиме A: CLI не найден)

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


CLI_MISSING = ("Claude Code CLI не найден ({cli}). Вопросы принимаю в очередь, но ответить пока не могу. "
               "Установите Claude Code или впишите полный путь к claude.exe в CLAUDE_CLI в файле .env "
               "и перезапустите бота (docs/TELEGRAM.md).")


def is_owner(user_id: int | None, secrets: Secrets) -> bool:
    return user_id is not None and user_id in secrets.allowed_ids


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


COMMANDS_LATER = {"/usage", "/report", "/research"}
FORCED = {"/legal": "legal", "/finance": "finance"}


def full_answer(root: Path, arg: str = "") -> str:
    """/full [id]: полный разбор с цитатами и метками к короткому ответу (outbox/<id>.md рядом с <id>.tg.md).
    Без id: последний ответ, у которого есть короткая версия."""
    out = root / "outbox"
    arg = (arg or "").strip()
    if arg:
        if not re.fullmatch(r"[\w.-]{1,80}", arg):
            return "Не понял номер задачи."
        p = out / f"{arg}.md"
        return p.read_text("utf-8") if p.exists() else f"Полного ответа {arg} нет."
    shorts = sorted(out.glob("*.tg.md"), key=lambda q: q.stat().st_mtime, reverse=True) if out.exists() else []
    for sp in shorts:
        p = sp.with_name(sp.name[:-len(".tg.md")] + ".md")
        if p.exists():
            return p.read_text("utf-8")
    return "Пока нет ответа с подробным разбором."


def laws_action(text: str, *, paused: bool, running: bool) -> tuple[str, str]:
    """Команда /laws: ("last", "") показать итог последней проверки, ("run", ответ) запустить проверку
    lex.uz в фоне, ("reply", ответ) только ответить. Решение без сети и без модели."""
    arg = text.split(maxsplit=1)[1].strip().lower() if len(text.split(maxsplit=1)) > 1 else ""
    if arg in ("last", "итог", "последняя"):
        return "last", ""
    if arg:
        return "reply", "Есть: /laws (проверить законы на lex.uz сейчас) и /laws last (итог последней проверки)."
    if paused:
        return "reply", "Пауза: проверку законов не запускаю. /resume снимет паузу."
    if running:
        return "reply", "Проверка законов уже идёт, итог пришлю."
    return "run", ("Запустил проверку законов на lex.uz: около 40 страниц с паузами, это 3–5 минут. "
                   "Итог пришлю. База сама не меняется.")


def handle_text(text: str, *, state: State, queue: Queue, cfg: Config, chat_id: int | None = None,
                extra: dict | None = None) -> str:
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
    forced = FORCED.get(cmd)  # принудительный выбор агента работает всегда (PLATFORM.md, раздел 6)
    if forced:
        text = text.split(maxsplit=1)[1] if len(text.split(maxsplit=1)) > 1 else ""
    elif cmd:
        return ("Не знаю такой команды. Есть: /app /status /queue /pause /resume /review /laws /quality /full /docs /doc /tag "
                "/docs_group /legal <вопрос> "
                "/finance <вопрос>.")
    if not text:
        return "Пустой вопрос."
    if re.search(r"https?://", text):
        note = " Ссылки в вопросе агент не открывает сам: это недоверенные данные (CLAUDE.md, раздел 4)."
    else:
        note = ""
    rt = route_question(state.root, text)
    if rt and rt.out_of_scope and not forced:
        return (f"Это вне моей области: {rt.reason}. В очередь не ставлю. "
                "Если это всё же правовой вопрос, пришлите его так: /legal <вопрос>; "
                "расчёт личных налогов: /finance <вопрос>.")
    agent = forced or (rt.agent if rt and rt.agent in ("legal", "finance") else "legal")
    more = {"route": route_dict(rt)} if rt else {}
    more.update(extra or {})
    task = queue.enqueue(text, chat_id=chat_id, agent=agent, extra=more or None)
    if state.paused:
        when = "Отвечу, когда снимете паузу."
    elif not state.cli_path:
        when = "Claude Code CLI не найден: отвечу, когда он появится (см. /status)."
    else:
        when = "Отвечу, как только освободится Claude Code."
    if task.get("redacted"):
        note += (" Из вопроса убрал персональные данные (" + ", ".join(task["redacted"]) +
                 "): для ответа они не нужны и не хранятся.")
    if rt and rt.urgent:
        note += " Вопрос срочный: отвечу на него первым."
    return f"Принял вопрос, задача {task['id']}. {when}{note}"


def route_question(root: Path, text: str):
    """Маршрут дирижёра без модели; без базы законов (тесты, первая установка) маршрута нет."""
    from ..core.knowledge import store
    db = root / store.DEFAULT_DB
    if not db.exists():
        return None
    from ..core.conductor import route
    try:
        return route(store.connect(db), text)
    except Exception:  # noqa: BLE001 — маршрут подсказка, вопрос не должен теряться
        logging.exception("route")
        return None


def answered_domain(task: dict, answer: str) -> dict:
    """Отрасль по нормам, процитированным в ответе (точнее маршрута по словам вопроса): пишется в задачу
    для статистики и разбора ошибок дирижёра. Ссылок нет: ничего не пишем."""
    from ..core.conductor import domain_from_answer
    try:
        dom, _ = domain_from_answer(answer or "")
    except Exception:  # noqa: BLE001 — статистика не должна ломать доставку ответа
        logging.exception("domain_from_answer")
        return {}
    if not dom:
        return {}
    routed = (task.get("route") or {}).get("domain")
    return {"answered_domain": dom, "route_mismatch": bool(routed and routed != dom)}


def route_dict(rt) -> dict:
    return {"agent": rt.agent, "domain": rt.domain, "urgent": rt.urgent, "risk": rt.risk,
            "confidence": rt.confidence, "language": rt.language}


def log_stranger(root: Path, state: State) -> None:
    """Чужие сообщения: только счётчик, без текста и без id (персональные данные третьих лиц не храним)."""
    state.strangers += 1
    log = root / "logs" / "telegram_strangers.json"
    log.parent.mkdir(parents=True, exist_ok=True)
    data = json.loads(log.read_text("utf-8")) if log.exists() else {}
    day = date.today().isoformat()
    data[day] = data.get(day, 0) + 1
    log.write_text(json.dumps(data, ensure_ascii=False, indent=1), "utf-8")


CONTEXT_LIMIT = 3
CONTEXT_DAYS = 7


def recent_dialog(root: Path, queue: Queue, chat_id: int | None, *, limit: int = CONTEXT_LIMIT) -> list[dict]:
    """Последние отвеченные вопросы этого же чата (work/done + outbox), от старых к новым: чтобы бот понимал
    продолжение разговора, в том числе после перезапуска. Чужой чат сюда не попадает."""
    if chat_id is None:
        return []
    since = (datetime.now() - timedelta(days=CONTEXT_DAYS)).strftime("%Y%m%d")
    out: list[dict] = []
    for p in sorted(queue.done.glob("*.json"), reverse=True):  # имя начинается с даты и времени
        if len(out) >= limit or p.name[:8] < since:
            break
        try:
            t = json.loads(p.read_text("utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if t.get("chat_id") != chat_id or t.get("status") != "done" or t.get("kind") == "book":
            continue
        answer = next((f"outbox/{t['id']}{ext}" for ext in (".tg.md", ".md")
                       if (root / "outbox" / f"{t['id']}{ext}").exists()), None)
        if answer:
            out.append({"id": t["id"], "question": t.get("question", ""), "answer_file": answer})
    return out[::-1]


async def process_one(*, root: Path, queue: Queue, state: State, cfg: Config, runner, send, on_finish=None) -> str:
    """Один шаг обработчика очереди. runner(task_id) -> RunResult, send(text, chat_id) -> отправка тому,
    кто задал вопрос (chat_id из задачи; None: всем разрешённым аккаунтам).
    Если в задаче есть message_id, первая часть ответа уходит как send(text, chat_id, reply_to=message_id).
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
    if task.get("kind", "question") != "book":
        task["context"] = recent_dialog(root, queue, task.get("chat_id"))
    queue.update(task, status="running", attempts=task["attempts"] + 1)
    res = await runner(task["id"])
    chat = task.get("chat_id")
    if res.ok:
        extra = answered_domain(task, res.answer)
        if getattr(res, "verification", None):
            extra["verification"] = res.verification
        queue.finish(task, "done", **extra)
        if task.get("cloud_id"):  # вопрос задан внутри приложения: в чате его ещё нет
            await send(echo(task["question"]), chat)
        for i, part in enumerate(split_message(res.answer)):
            if i == 0 and task.get("message_id"):  # ответ цитирует вопрос: видно, на что он
                await send(part, chat, reply_to=task["message_id"])
            else:
                await send(part, chat)
        if on_finish:
            await on_finish(task, True, res.answer)
        return "done"
    if task["attempts"] >= cfg.max_attempts:
        queue.finish(task, "failed", error=res.error[:300])
        if on_finish:
            await on_finish(task, False, "")
        await send(f"Не смог ответить на задачу {task['id']} после {task['attempts']} попыток. "
                   "Задача в work/done/, разберу в ближайшей сессии.", chat)
        return "failed"
    queue.update(task, status="queued", error=res.error[:300])
    if task["attempts"] == 1:
        await send(f"Сейчас не смог ответить на задачу {task['id']}, поставил в очередь и повторю позже.", chat)
    return "retry"
