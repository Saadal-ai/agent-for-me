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
    c = pt.property_tax(30_000_000, 70, year=2026)
    assert c.amount == round(42_000_000 * 0.36 / 100) and "NK 420:3" in c.cites
    assert sum(x for _, x in c.schedule) == c.amount and c.schedule[0][0] == "до 15 апреля"
    assert pt.property_rate(300, in_city=True, business=False)[0] == 0.48
    assert pt.property_rate(600, in_city=True, business=False)[0] == 0.64
    assert pt.property_rate(600, in_city=False, business=False)[0] == 0.48
    half = pt.property_tax(100_000_000, 70, months=6, coefficient=1.2, year=2026)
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
    land = t("437", 2).replace(" ", "")
    assert "1зона2зона3зона4зона5зона18561574129010147" in land
    for region, v in [("Самаркандская", 463), ("Ферганская", 392), ("Сырдарьинская", 297), ("Сурхандарьинская", 353)]:
        assert f"{region}область{v}" in land
    assert "трехкратном" in t("437", 12) and "15 апреля и 15 октября" in t("440", 4)


def test_finance_gold_all_pass():
    import subprocess, sys
    r = subprocess.run([sys.executable, "-X", "utf8", "scripts/eval_finance.py"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout


def test_penya_cap_zru1205(tmp_path):
    csv = tmp_path / "r.csv"
    csv.write_text("value_percent,valid_from,basis,source_url,verified\n30,01.01.2010,x,u,true\n", "utf-8")
    c = pt.penya(1_000_000, date(2010, 1, 1), date(2026, 12, 1), path=csv)  # без потолка было бы больше недоимки
    assert c.amount == 1_000_000 and any("ЗРУ-1205" in w for w in c.warnings)


def test_pending_changes_listed():
    from src.core.pending import pending_for
    assert any("пеня" in c["quote_uz"].lower() for c in pending_for("NK", "110") if "quote_uz" in c)
    assert pending_for("NK", "9999") == []
    assert pending_for("NK", "110", language="uz") == []  # узбекский текст уже с изменением
    assert pending_for("NK", "110", language="ru")


def test_exempt_limits_match_law_text():
    from src.core.knowledge import store
    con = store.connect()
    t = lambda a, p: store.get_part(con, "NK", a, language="ru")[p - 1]["text"]
    if not store.get_part(con, "NK", "378", language="ru"):
        pytest.skip("НК не загружен")
    words = {4.22: "4,22-кратного", 2.11: "2,11-кратного", 80: "восьмидесятикратного", 8: "восьмикратного",
             100: "стократного"}
    for kind, (mult, unit, cite, _) in pt.EXEMPT_LIMITS.items():
        art, part = cite.split()[1].split(":")
        text = t(art, int(part))
        assert words[mult] in text, kind
        assert ("базовой расчетной" in text) == (unit == "brv"), kind
    head = t("380", 1)
    assert "1,41-кратной" in head and "3-кратного" in head and "пункте 3" in head
    assert "только одна" in t("380", 11)


def test_ndfl_exempt_and_benefit():
    d = date(2026, 10, 1)  # МРОТ 1 360 000 (УП-115)
    r = pt.ndfl_exempt("material_aid", 8_000_000, d)
    assert r.amount == round((8_000_000 - round(4.22 * 1_360_000)) * 0.12)
    assert pt.ndfl_exempt("gifts", 1_000_000, d).amount == 0
    assert pt.ndfl_exempt("courses", 5_000_000, d).amount == round((5_000_000 - 8 * 440_000) * 0.12)
    old = pt.ndfl_exempt("material_aid", 8_000_000, date(2026, 3, 1))  # МРОТ 1 271 000 (УП-91)
    assert old.amount == round((8_000_000 - round(4.22 * 1_271_000)) * 0.12)
    b = pt.ndfl_benefit(5_000_000, 12, d, group="disabled")
    assert b.amount == round((5_000_000 - 3 * 1_360_000) * 0.12) * 12
    g = pt.ndfl_benefit(3_000_000, 6, d)
    assert g.amount == round((3_000_000 - round(1.41 * 1_360_000)) * 0.12) * 6
    with pytest.raises(ValueError):
        pt.ndfl_exempt("unknown", 1, d)
