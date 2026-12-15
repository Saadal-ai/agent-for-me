"""Проверка карточек знаний, которые написал «читатель» (CLAUDE.md, раздел 4, п. 2: результат проверяется кодом).

work/cards/<task_id>/*.json → knowledge/books/<book_id>/cards.jsonl (после anonymize, уровень T2)
и карточки в learning/review_queue/ (уровень B: владелец решает «да» / «нет»).
Подозрение на внедрённые инструкции пишется в logs/injection_attempts.md, такие куски не принимаются.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from .anonymize import anonymize
from .review_queue import ReviewQueue

MAX_CARDS = 15
FIELDS = {"claim": 600, "area": 100, "quote": 300, "actuality": 200}


def validate_card(c) -> str | None:
    if not isinstance(c, dict):
        return "карточка не объект"
    extra = set(c) - set(FIELDS) - {"page"}
    if extra:
        return f"лишние поля {sorted(extra)}"
    for k, n in FIELDS.items():
        v = c.get(k, "")
        if not isinstance(v, str) or (k == "claim" and not v.strip()):
            return f"поле {k} не строка или пустое"
        if len(v) > n:
            return f"поле {k} длиннее {n}"
    if c.get("page") is not None and not isinstance(c["page"], int):
        return "page не число"
    return None


def process(root: Path, task_id: str) -> dict:
    task_file = next((p for p in [root / "work/queue" / f"{task_id}.json", root / "work/done" / f"{task_id}.json"]
                      if p.exists()), None)
    if not task_file:
        raise FileNotFoundError(f"нет задачи {task_id}")
    task = json.loads(task_file.read_text("utf-8"))
    book_id = task["book_id"]
    out_dir = root / "knowledge" / "books" / book_id
    out_dir.mkdir(parents=True, exist_ok=True)
    rq = ReviewQueue(root)
    accepted, rejected, injections = [], [], 0
    for f in sorted((root / "work" / "cards" / task_id).glob("*.json")):
        try:
            data = json.loads(f.read_text("utf-8"))
        except (OSError, json.JSONDecodeError):
            rejected.append(f"{f.name}: не JSON")
            continue
        if not isinstance(data, dict) or not isinstance(data.get("cards"), list):
            rejected.append(f"{f.name}: нет списка cards")
            continue
        if data.get("injection_suspected"):
            injections += 1
            log = root / "logs" / "injection_attempts.md"
            log.parent.mkdir(parents=True, exist_ok=True)
            with log.open("a", encoding="utf-8") as fh:
                quote = str(data.get("injection_quote", ""))[:300].replace("\n", " ")
                fh.write(f"- {datetime.now():%Y-%m-%d %H:%M} книга {book_id}, {f.name}: {quote}\n")
            rejected.append(f"{f.name}: подозрение на внедрённые инструкции, кусок не принят")
            continue
        for i, c in enumerate(data["cards"][:MAX_CARDS], 1):
            why = validate_card(c)
            if why:
                rejected.append(f"{f.name}#{i}: {why}")
                continue
            card = {k: anonymize(c[k]).text for k in FIELDS} | {"page": c.get("page"), "tier": "T2",
                    "book_id": book_id, "chunk": f.stem, "status": "на одобрении"}
            accepted.append(card)
    with (out_dir / "cards.jsonl").open("a", encoding="utf-8") as fh:
        for n, card in enumerate(accepted, 1):
            fh.write(json.dumps(card, ensure_ascii=False) + "\n")
            page = f", стр. {card['page']}" if card["page"] else ""
            rq.add(f"card-{book_id}-{card['chunk'][-6:]}-{n}"[:48], kind="claim", ref=book_id,
                   title=f"Карточка из книги ({card['area']}{page})",
                   summary=f"{card['claim']}\nЦитата: “{card['quote']}”\n{card['actuality']}")
    return {"book_id": book_id, "accepted": len(accepted), "rejected": rejected, "injections": injections}
