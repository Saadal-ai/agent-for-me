"""Точность маршрутов дирижёра на tests/router_gold/router_gold.jsonl (PLATFORM.md, раздел 6; цель 95%).

  python -X utf8 scripts/eval_router.py [--split train|dev|test|all] [-v]
Верный маршрут: совпали агент и отрасль. Настройка по train и dev, test только для оценки.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.core.conductor import route  # noqa: E402
from src.core.knowledge import store  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="all")
    ap.add_argument("-v", action="store_true")
    a = ap.parse_args()
    rows = [json.loads(x) for x in (ROOT / "tests/router_gold/router_gold.jsonl").read_text("utf-8").splitlines() if x.strip()]
    if a.split != "all":
        rows = [r for r in rows if r["split"] == a.split]
    con = store.connect(ROOT / store.DEFAULT_DB)
    ok = 0
    ok_agent = 0
    by: dict[str, list[int]] = {}
    for r in rows:
        rt = route(con, r["text"])
        good = rt.agent == r["agent"] and rt.domain == r["domain"]
        ok += good
        ok_agent += rt.agent == r["agent"]
        by.setdefault(r["domain"], [0, 0])
        by[r["domain"]][0] += good
        by[r["domain"]][1] += 1
        if a.v and not good:
            print(f"{r['id']}: ждали {r['agent']}/{r['domain']}, получили {rt.agent}/{rt.domain} "
                  f"({rt.confidence}) {r['text'][:70]}")
    print(f"маршруты {a.split}: {ok}/{len(rows)} = {ok / len(rows):.0%}; "
          + ", ".join(f"{d}: {v[0]}/{v[1]}" for d, v in sorted(by.items()))
          + f"; только агент: {ok_agent}/{len(rows)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
