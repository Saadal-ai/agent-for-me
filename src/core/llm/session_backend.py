"""session_backend: задачу из очереди выполняет Claude Code в фоне (`claude -p`), режим A.

Флаги сверены с документацией Claude Code (code.claude.com/docs/en/cli-reference, 14.12.2026):
  -p                       неинтерактивный режим;
  --settings FILE          узкий профиль прав .claude/settings.auto.json;
  --setting-sources local  не подмешивать широкие права из .claude/settings.json и пользовательских настроек;
  --permission-mode dontAsk всё, что не разрешено явно, отклоняется (подтверждать некому);
  --max-turns N, --output-format text, --no-session-persistence.
Текст вопроса в командную строку не попадает: Claude читает его из файла задачи.
"""
from __future__ import annotations

import asyncio
import os
import shutil
from dataclasses import dataclass
from pathlib import Path

from ..anonymize import scrub_tree

AUTO_SETTINGS = ".claude/settings.auto.json"


def build_prompt(task_id: str) -> str:
    return (
        f"Фоновая задача {task_id} из Telegram владельца. Прочитай work/queue/{task_id}.json: поле question это "
        "вопрос владельца. Ответь по навыку .claude/skills/legal-answer/SKILL.md и CLAUDE.md, на языке вопроса. "
        f"Запиши ответ в outbox/{task_id}.md и проверяй командой "
        f".venv/Scripts/python.exe -X utf8 -m src.cli check outbox/{task_id}.md, пока не будет ПРОЙДЕНО. "
        "Человека для подтверждений нет: если нужно действие вне разрешённого, не делай его, а напиши об этом "
        "в ответе вопросом владельцу. Ничего не удаляй, в интернет не ходи."
    )


def build_command(claude_bin: str, task_id: str, *, max_turns: int = 40) -> list[str]:
    return [
        claude_bin, "-p", build_prompt(task_id),
        "--settings", AUTO_SETTINGS,
        "--setting-sources", "local",
        "--permission-mode", "dontAsk",
        "--max-turns", str(max_turns),
        "--output-format", "text",
        "--no-session-persistence",
    ]


def find_cli(cli: str, which=shutil.which) -> str | None:
    """Полный путь к Claude Code CLI или None. Путь из .env проверяется как файл, имя ищется в PATH."""
    p = Path(cli)
    if p.is_absolute() or len(p.parts) > 1:
        return str(p) if p.is_file() else None
    return which(cli)


@dataclass
class RunResult:
    ok: bool
    answer: str = ""
    error: str = ""


def child_env() -> dict:
    """Окружение для claude без секретов бота: токен Telegram дочернему процессу не нужен."""
    env = dict(os.environ)
    for k in list(env):
        if k.startswith("TELEGRAM_"):
            env.pop(k)
    return env


def scrub_learning(root: Path) -> dict:
    """После фонового запуска: всё, что агент записал в learning/ и knowledge/ (кроме законов), без персональных данных."""
    out = scrub_tree(root / "learning")
    out.update(scrub_tree(root / "knowledge", skip=("laws", "reference")))
    return out


async def run_task(root: Path, claude_bin: str, task_id: str, *, timeout_s: int = 600,
                   max_turns: int = 40) -> RunResult:
    cmd = build_command(claude_bin, task_id, max_turns=max_turns)
    try:
        proc = await asyncio.create_subprocess_exec(*cmd, cwd=str(root), env=child_env(),
                                                    stdout=asyncio.subprocess.PIPE,
                                                    stderr=asyncio.subprocess.PIPE)
    except (FileNotFoundError, PermissionError) as e:
        return RunResult(False, error=f"не удалось запустить Claude Code: {e.__class__.__name__}")
    try:
        out, err = await asyncio.wait_for(proc.communicate(), timeout=timeout_s)
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        return RunResult(False, error=f"таймаут {timeout_s} с")
    scrub_learning(root)
    answer_file = root / "outbox" / f"{task_id}.md"
    if answer_file.exists():
        return RunResult(True, answer=answer_file.read_text("utf-8"))
    tail = (err or out or b"").decode("utf-8", "replace")[-300:]
    return RunResult(False, error=f"код {proc.returncode}, ответа нет. {tail}")
