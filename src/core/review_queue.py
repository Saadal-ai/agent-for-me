"""Очередь на одобрение владельцем (PLATFORM.md, раздел 10.3, уровень B): learning/review_queue/.

Одна карточка = один JSON-файл. Карточки приходят в Telegram одним дайджестом в день
(config/schedule.yaml: digest_time, вне quiet_hours) с кнопками «да» / «нет».
Кнопки рисует и принимает транспортный скрипт без модели; решение пишется в карточку.
Одобрение образцового ответа (kind=example) отмечается в agents/legal/examples/candidates.yaml.
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime, time, timedelta, timezone
from pathlib import Path

import yaml

TASHKENT = timezone(timedelta(hours=5))  # CLAUDE.md, раздел 2: UTC+5, пока владелец не скажет иное
CALLBACK_RE = re.compile(r"^rv:([A-Za-z0-9_.-]{1,48}):(y|n)$")
CANDIDATES = Path("agents/legal/examples/candidates.yaml")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class ReviewQueue:
    def __init__(self, root: Path):
        self.root = root
        self.dir = root / "learning" / "review_queue"
        self.dir.mkdir(parents=True, exist_ok=True)

    def _path(self, rid: str) -> Path:
        if not re.fullmatch(r"[A-Za-z0-9_.-]{1,48}", rid):
            raise ValueError("недопустимый id карточки")
        return self.dir / f"{rid}.json"

    def _write(self, item: dict) -> None:
        p = self._path(item["id"])
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(item, ensure_ascii=False, indent=1), "utf-8")
        os.replace(tmp, p)

    def add(self, rid: str, *, kind: str, title: str, summary: str, ref: str = "", level: str = "B") -> dict:
        p = self._path(rid)
        if p.exists():
            return json.loads(p.read_text("utf-8"))  # уже в очереди: не дублируем и не сбрасываем решение
        item = {"id": rid, "kind": kind, "level": level, "title": title, "summary": summary, "ref": ref,
                "created": _now(), "status": "pending", "sent": 0, "decided_at": None}
        self._write(item)
        return item

    def get(self, rid: str) -> dict | None:
        p = self._path(rid)
        return json.loads(p.read_text("utf-8")) if p.exists() else None

    def pending(self) -> list[dict]:
        items = [json.loads(p.read_text("utf-8")) for p in sorted(self.dir.glob("*.json"))]
        return [i for i in items if i["status"] == "pending"]

    def mark_sent(self, rid: str) -> None:
        item = self.get(rid)
        if item:
            item["sent"] += 1
            self._write(item)

    def decide(self, rid: str, approve: bool) -> dict | None:
        item = self.get(rid)
        if not item or item["status"] != "pending":
            return item
        item["status"] = "approved" if approve else "rejected"
        item["decided_at"] = _now()
        self._write(item)
        if item["kind"] == "example":
            self._apply_example(item)
        elif item["kind"] in ("source", "request"):
            from .research import apply_decision
            apply_decision(self.root, item)
        return item

    def _apply_example(self, item: dict) -> None:
        path = self.root / CANDIDATES
        if not path.exists():
            return
        data = yaml.safe_load(path.read_text("utf-8")) or {}
        changed = False
        for c in data.get("candidates", []):
            if c.get("id") == item["ref"]:
                c["approved_owner"] = item["status"] == "approved"
                changed = True
        if changed:
            header = "# Кандидаты в образцовые ответы (approved_owner: решение владельца из Telegram-дайджеста)\n"
            path.write_text(header + yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=200), "utf-8")


def parse_callback(data: str) -> tuple[str, bool] | None:
    """«rv:<id>:y|n» → (id, одобрено). Всё остальное: None (данные кнопки не доверяем)."""
    m = CALLBACK_RE.match(data or "")
    return (m.group(1), m.group(2) == "y") if m else None


def _hm(s: str) -> time:
    h, m = s.split(":")
    return time(int(h), int(m))


def in_quiet_hours(now: datetime, quiet: str) -> bool:
    start, end = (_hm(x) for x in quiet.split("-"))
    t = now.astimezone(TASHKENT).time()
    return (start <= t or t < end) if start > end else (start <= t < end)


def digest_due(now: datetime, *, digest_time: str, quiet_hours: str, last_sent_day: str | None) -> bool:
    """Пора ли слать дайджест: наступило digest_time по Ташкенту, сегодня ещё не слали, не тихие часы."""
    local = now.astimezone(TASHKENT)
    if last_sent_day == local.date().isoformat():
        return False
    if in_quiet_hours(now, quiet_hours):
        return False
    return local.time() >= _hm(digest_time)


MAX_REQUESTS_PER_DIGEST = 3  # PLATFORM.md, раздел 9: не более 3 запросов владельцу в день (дайджест раз в день)


def digest_cards(items: list[dict], limit: int = 10) -> list[tuple[str, str]]:
    """(текст карточки, id) для первых limit карточек; запросов владельцу не больше 3; текст без разметки."""
    out = []
    picked, n_req = [], 0
    for i in items:
        if i.get("kind") == "request":
            if n_req >= MAX_REQUESTS_PER_DIGEST:
                continue
            n_req += 1
        picked.append(i)
    for i in picked[:limit]:
        text = f"[{i['level']}] {i['title']}\n{i['summary']}"
        if i.get("ref"):
            text += f"\nСсылка: {i['ref']}"
        out.append((text[:3500], i["id"]))
    return out
