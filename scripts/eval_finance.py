"""Эталоны финансового агента: суммы, посчитанные вручную, против инструментов кода (без модели).

  python -X utf8 scripts/eval_finance.py [-v]
Ожидаемые суммы в agents/finance/gold/calc_gold.jsonl посчитаны отдельно от кода; совпадение до сума.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.core.tools import personal_tax as pt  # noqa: E402


def _d(s: str) -> date:
    d, m, y = s.split(".")
    return date(int(y), int(m), int(d))


def run(item: dict) -> pt.Calc:
    a = item["args"]
    if item["tool"] == "ndfl":
        return pt.ndfl(a["income"], kind=a.get("kind", "general"))
    if item["tool"] == "property":
        return pt.property_tax(a["cadastral_value"], a["area_m2"], in_city=a.get("in_city", True),
                               business=a.get("business", False), months=a.get("months", 12),
                               coefficient=a.get("coefficient", 1.0))
    return pt.penya(a["unpaid"], _d(a["due"]), _d(a["paid"]), path=ROOT / pt.REFI_CSV)


def main() -> int:
    ap = argparse.ArgumentParser(); ap.add_argument("-v", action="store_true")
    a = ap.parse_args()
    items = [json.loads(x) for x in (ROOT / "agents/finance/gold/calc_gold.jsonl").read_text("utf-8").splitlines() if x.strip()]
    ok = 0
    for it in items:
        c = run(it)
        good = (c.amount == it["expected"] and all(x in c.cites for x in it["cites"])
                and ("schedule" not in it or [v for _, v in c.schedule] == it["schedule"]))
        ok += good
        if a.v or not good:
            print(f"{it['id']}: {'ok' if good else 'FAIL'} {c.amount} (ждали {it['expected']}) {c.cites}")
    print(f"расчёты: {ok}/{len(items)}")
    return 0 if ok == len(items) else 1


if __name__ == "__main__":
    raise SystemExit(main())
