"""Очередь задач work/queue/ (CLAUDE.md, раздел 1): один JSON-файл на задачу.

Состояния: queued → running → done | failed (после max_attempts) ; при сбое снова queued.
Готовые и упавшие задачи переносятся в work/done/. Всё в файлах: ничего не теряется при выключении.
"""
from __future__ import annotations

import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .anonymize import anonymize


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Queue:
    def __init__(self, root: Path):
        self.dir = root / "work" / "queue"
        self.done = root / "work" / "done"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.done.mkdir(parents=True, exist_ok=True)

    def _write(self, path: Path, task: dict) -> None:
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(task, ensure_ascii=False, indent=2), "utf-8")
        os.replace(tmp, path)  # атомарная замена: файл не бывает наполовину записан

    def enqueue(self, question: str, *, source: str = "telegram", agent: str = "legal",
                chat_id: int | None = None, kind: str = "question", extra: dict | None = None) -> dict:
        tid = datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
        clean = anonymize(question)  # в файл задачи персональные данные не попадают (CLAUDE.md, раздел 3)
        task = {"id": tid, "created": _now(), "source": source, "agent": agent, "question": clean.text,
                "redacted": clean.found,
                "status": "queued", "attempts": 0, "history": [], "chat_id": chat_id, "kind": kind,
                **(extra or {})}
        self._write(self.dir / f"{tid}.json", task)
        return task

    def pending(self) -> list[dict]:
        out = []
        for p in sorted(self.dir.glob("*.json")):
            try:
                out.append(json.loads(p.read_text("utf-8")))
            except (OSError, json.JSONDecodeError):
                continue
        return out

    def next_task(self) -> dict | None:
        """Срочные (route.urgent: задержали, обыск, повестка) первыми, дальше по времени постановки."""
        ready = [t for t in self.pending() if t["status"] in ("queued", "running")]  # running после сбоя питания
        if not ready:
            return None
        return sorted(ready, key=lambda t: not (t.get("route") or {}).get("urgent", False))[0]

    def update(self, task: dict, **changes) -> dict:
        task.update(changes)
        task["history"].append({"at": _now(), **{k: v for k, v in changes.items() if k != "answer"}})
        self._write(self.dir / f"{task['id']}.json", task)
        return task

    def finish(self, task: dict, status: str, **changes) -> dict:
        self.update(task, status=status, **changes)
        src = self.dir / f"{task['id']}.json"
        os.replace(src, self.done / src.name)
        return task
