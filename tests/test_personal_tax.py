"""Финансовые расчёты: ставки сверяются с текстом НК в базе, арифметика проверяется на примерах."""
from datetime import date
from pathlib import Path

import pytest

from src.core.tools import personal_tax as pt

DB = Path("knowledge/laws/laws.sqlite")


def test_ndfl():
    c = pt.ndfl(10_000_000)
    assert c.amount == 1_200_000 and "NK 381:1" in c.cites
    assert pt.ndfl(1_000_000, kind="dividends_interest").amount == 50_000


def test_property_tax_min_base_and_schedule():
    c = pt.property_tax(30_000_000, 70)
    assert c.amount == round(42_000_000 * 0.36 / 100) and "NK 420:3" in c.cites
    assert sum(x for _, x in c.schedule) == c.amount and c.schedule[0][0] == "до 15 апреля"
    assert pt.property_rate(300, in_city=True, business=False)[0] == 0.48
    assert pt.property_rate(600, in_city=True, business=False)[0] == 0.64
    assert pt.property_rate(600, in_city=False, business=False)[0] == 0.48
    half = pt.property_tax(100_000_000, 70, months=6, coefficient=1.2)
    assert half.amount == round(100_000_000 * 0.0036 * 1.2 * 0.5)
    with pytest.raises(ValueError):
        pt.property_tax(1, 1, coefficient=2.0)


def test_penya(tmp_path):
    csv = tmp_path / "r.csv"
    csv.write_text("value_percent,valid_from,basis,source_url,verified\n15,01.01.2025,x,u,true\n", "utf-8")
    c = pt.penya(3_000_000, date(2026, 4, 1), date(2026, 4, 11), path=csv)
    assert c.amount == round(3_000_000 * 10 * 15 / 300 / 100)  # 10 дней × 0,05% в день
    assert pt.penya(1, date(2026, 4, 1), date(2026, 4, 1), path=csv).amount == 0


@pytest.mark.skipif(not DB.exists(), reason="нет базы законов")
def test_rates_match_law_text():
    from src.core.knowledge import store
    con = store.connect()
    t = lambda a, p: store.get_part(con, "NK", a, language="ru")[p - 1]["text"]
    assert "12 процентов" in t("381", 1) and "5 процентов" in t("381", 2)
    tbl = t("422", 2)
    for v in ("0,36", "0,48", "0,64", "1,5"):
        assert v in tbl
    assert "сорока двух миллионов" in t("420", 3)
    assert "одной трехсотой" in t("110", 12)
    assert "15 апреля и 15 октября" in t("423", 13)


def test_finance_gold_all_pass():
    import subprocess, sys
    r = subprocess.run([sys.executable, "-X", "utf8", "scripts/eval_finance.py"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout
