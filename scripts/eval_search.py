"""Полнота поиска на эталонах: доля вопросов, где хотя бы одна ожидаемая норма (код + статья/пункт)
есть в первых k результатах поиска по тексту вопроса, и доля найденных ожидаемых статей.

  python -X utf8 scripts/eval_search.py [-k 8] [--split all]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.core.knowledge import store  # noqa: E402
from src.core.knowledge.normalize import detect_language  # noqa: E402
from src.core.retrieval.search import search  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("-k", type=int, default=8)
    ap.add_argument("--split", default="all")
    ap.add_argument("-v", action="store_true")
    ap.add_argument("--min-id", default="", help="только эталоны с id не меньше (например gold-0139)")
    a = ap.parse_args()
    recs = [json.loads(x) for x in (ROOT / "agents/legal/gold/gold.jsonl").read_text("utf-8").splitlines() if x.strip()]
    if a.split != "all":
        recs = [r for r in recs if r["split"] == a.split]
    if a.min_id:
        recs = [r for r in recs if r["id"].startswith("gold-") and r["id"] >= a.min_id]
    con = store.connect(ROOT / store.DEFAULT_DB)
    by_lang: dict[str, list[int]] = {}
    any_hit = arts_hit = arts_total = 0
    for r in recs:
        rows = search(con, r["question"], language=detect_language(r["question"]), k=a.k)
        got = {(x["code"], x["article"]) for x in rows}
        exp = {(c.split()[0], c.split()[1].split(":")[0]) for c in r["expected_citations"]}
        h = len(exp & got)
        arts_hit += h
        arts_total += len(exp)
        any_hit += h > 0
        by_lang.setdefault(r["lang"], [0, 0])
        by_lang[r["lang"]][0] += h > 0
        by_lang[r["lang"]][1] += 1
        if a.v:
            print(f"{r['id']} ({r['lang']}): {h}/{len(exp)}  нашёл {sorted(got)[:5]}")
    print(f"k={a.k}: вопросов с найденной нормой {any_hit}/{len(recs)}, статей {arts_hit}/{arts_total}; "
          + ", ".join(f"{l}: {v[0]}/{v[1]}" for l, v in by_lang.items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
