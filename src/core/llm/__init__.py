"""core/llm: один интерфейс, два бэкенда (CLAUDE.md, раздел 1).

Задача всегда JSON-файл одного формата в work/queue/ (src/core/queue.py). Дирижёр, Telegram и обучение
работают с бэкендом только через этот интерфейс:

    backend = get_backend(root)            # режим из config/mode.yaml
    ok, why = backend.available()          # можно ли сейчас выполнять задачи
    res = await backend.run(task_id)       # RunResult(ok, answer, error)

- mode: claude_code_only (режим A) → SessionBackend: задачу выполняет Claude Code в фоне (`claude -p`);
- mode: api (режим B) → ApiBackend: заготовка. Подключается, когда владелец скажет «теперь есть API»
  (OPERATIONS.md, раздел 14: бюджет в деньгах). Всё, что уходит во внешний сервис, сначала проходит anonymize.
Переход A → B это смена `mode` в config/mode.yaml, код вызывающих не меняется.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Protocol

import yaml

from ..anonymize import anonymize
from .session_backend import RunResult, find_cli, run_task

__all__ = ["LLMBackend", "SessionBackend", "ApiBackend", "RunResult", "get_backend", "read_mode"]


class LLMBackend(Protocol):
    name: str

    def available(self) -> tuple[bool, str]: ...

    async def run(self, task_id: str) -> RunResult: ...


class SessionBackend:
    """Режим A: Claude Code на компьютере владельца, задача из work/queue/<id>.json."""

    name = "session"

    def __init__(self, root: Path, *, claude_bin: str = "claude", timeout_s: int = 600, max_turns: int = 40,
                 which=None):
        self.root, self.claude_bin, self.timeout_s, self.max_turns = root, claude_bin, timeout_s, max_turns
        self._which = which
        self.cli_path: str | None = None
        self.refresh()

    def refresh(self) -> None:
        """Заново ищет CLI: его могли установить, пока бот работал."""
        self.cli_path = find_cli(self.claude_bin, **({"which": self._which} if self._which else {}))

    def available(self) -> tuple[bool, str]:
        if self.cli_path:
            return True, "Claude Code CLI найден"
        return False, f"Claude Code CLI не найден ({self.claude_bin})"

    async def run(self, task_id: str) -> RunResult:
        if not self.cli_path:
            return RunResult(False, error=self.available()[1])
        return await run_task(self.root, self.cli_path, task_id, timeout_s=self.timeout_s, max_turns=self.max_turns)


class ApiBackend:
    """Режим B (заготовка): ответ через Claude API. Пока не подключён: ключа нет, решение владельца 13.12.2026."""

    name = "api"

    def __init__(self, root: Path, **_):
        self.root = root

    def available(self) -> tuple[bool, str]:
        return False, "режим api ещё не подключён (нужен ключ API и бюджет, OPERATIONS.md, раздел 14)"

    def payload(self, task_id: str) -> dict:
        """То, что ушло бы во внешний сервис: только вопрос, после anonymize (CLAUDE.md, раздел 3)."""
        task = json.loads((self.root / "work" / "queue" / f"{task_id}.json").read_text("utf-8"))
        return {"task_id": task_id, "agent": task.get("agent", "legal"),
                "question": anonymize(task["question"]).text}

    async def run(self, task_id: str) -> RunResult:
        return RunResult(False, error=self.available()[1])


BACKENDS = {"claude_code_only": SessionBackend, "api": ApiBackend}


def read_mode(root: Path) -> str:
    p = root / "config" / "mode.yaml"
    data = yaml.safe_load(p.read_text("utf-8")) if p.exists() else {}
    return (data or {}).get("mode", "claude_code_only")


def get_backend(root: Path, mode: str | None = None, **kwargs) -> LLMBackend:
    mode = mode or read_mode(root)
    if mode not in BACKENDS:
        raise ValueError(f"неизвестный режим {mode!r} в config/mode.yaml: ожидается {', '.join(BACKENDS)}")
    return BACKENDS[mode](root, **kwargs)
