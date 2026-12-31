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
from src.core.tools import business_tax as bt  # noqa: E402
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
                               coefficient=a.get("coefficient", 1.0), year=a.get("year", 2026))
    if item["tool"] == "ndfl_exempt":
        return pt.ndfl_exempt(a["kind"], a["amount"], _d(a["date"]))
    if item["tool"] == "ndfl_benefit":
        return pt.ndfl_benefit(a["monthly_income"], a["months"], _d(a["date"]), group=a.get("group", "general"))
    if item["tool"] == "depreciation":
        from src.core.tools import accounting as acc
        return acc.depreciation(a["cost"], a["life_years"], method=a.get("method", "straight"), salvage=a.get("salvage", 0),
                                year=a.get("year", 1), units_total=a.get("units_total"), units_year=a.get("units_year"))
    if item["tool"] == "inventory":
        from src.core.tools import accounting as acc
        return acc.inventory_cost([tuple(x) for x in a["lots"]], a["issued"], method=a.get("method", "fifo"))
    if item["tool"] == "alimony":
        from src.core.tools import family
        return family.child_support(a["monthly_income"], a["children"], _d(a["date"]))
    if item["tool"] == "payroll":
        return bt.payroll(a["gross"], category=a.get("category", "general"))
    if item["tool"] == "legal_land":
        return bt.legal_land_tax(a["area_m2"], a["region"], coefficient=a.get("coefficient", 1.0), months=a.get("months", 12),
                                 unfinished=a.get("unfinished", False), no_docs=a.get("no_docs", False),
                                 turnover_payer=a.get("turnover_payer", False),
                                 individual_business=a.get("individual_business", False),
                                 year=a.get("year", 2026))
    if item["tool"] == "land":
        return pt.land_tax(a["area_m2"], a["region"], coefficient=a.get("coefficient", 1.0), months=a.get("months", 12),
                           triple=a.get("triple", False), year=a.get("year", 2026))
    if item["tool"] == "penya":
        return pt.penya(a["unpaid"], _d(a["due"]), _d(a["paid"]), path=ROOT / pt.REFI_CSV)
    if item["tool"] == "turnover":
        return bt.turnover_tax(a["turnover"], category=a.get("category", "general"), year_income=a.get("year_income"),
                               year=a.get("year", 2026))
    if item["tool"] == "vat":
        return bt.vat(a["sales_base"], a.get("input_vat", 0))
    if item["tool"] == "vat_from_gross":
        return bt.vat_from_gross(a["gross"])
    if item["tool"] == "profit":
        return bt.profit_tax(a["profit"], category=a.get("category", "general"), year=a.get("year", 2026))
    if item["tool"] == "legal_property":
        return bt.legal_property_tax(a["value"], a.get("area_m2", 0), location=a.get("location", "tashkent"),
                                     kind=a.get("kind", "general"), turnover_payer=a.get("turnover_payer", False),
                                     year=a.get("year", 2026))
    return bt.social_tax(a["payroll"], category=a.get("category", "general"))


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
