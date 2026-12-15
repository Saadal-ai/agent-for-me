"""Ставит кандидатов в образцовые ответы в очередь на одобрение владельцем (learning/review_queue/).

  python -X utf8 scripts/review_add_examples.py [--all]
По умолчанию только кандидаты без замечаний verifier (minor_issues: 0). Карточка: вопрос и начало ответа.
Решение владельца приходит кнопкой в Telegram-дайджесте и отмечается в candidates.yaml (approved_owner).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.core.review_queue import CANDIDATES, ReviewQueue  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true", help="и кандидатов с мелкими замечаниями")
    a = ap.parse_args()
    gold = {}
    for line in (ROOT / "agents/legal/gold/gold.jsonl").read_text("utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            gold[r["id"]] = r
    rq = ReviewQueue(ROOT)
    n = 0
    for c in yaml.safe_load((ROOT / CANDIDATES).read_text("utf-8"))["candidates"]:
        if c.get("approved_owner") or (c.get("minor_issues", 0) and not a.all):
            continue
        answer = (ROOT / c["file"]).read_text("utf-8")
        body = answer[:1200].rstrip() + ("…" if len(answer) > 1200 else "")
        rq.add(f"ex-{c['id']}", kind="example", ref=c["id"],
               title=f"Образцовый ответ? {gold[c['id']]['question']}",
               summary=f"{body}\n\nПолностью: {c['file']}. Да = брать как образец структуры (не проверено юристом).")
        n += 1
    print(f"в очереди на одобрение: {len(rq.pending())} (добавлено или уже было: {n})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
