"""Прежние редакции НК (2023–2025), закон о занятости и ПП-4742 (28.12.2026)."""
from datetime import date

import pytest

from src import cli
from src.core.knowledge import store
from src.core.retrieval.search import search
from src.core.tools.unregistered import unregistered
from src.core.verifier.citations import check_answer

TODAY = date(2026, 12, 28)
YEARS = ("01.01.2023", "01.01.2024", "01.01.2025")


@pytest.fixture(scope="module")
def con():
    c = store.connect()
    if not {("NK", l, y) for l in ("ru", "uz") for y in YEARS} <= store.past_loaded(c) or ("BAND", "ru") not in store.loaded_acts(c):
        pytest.skip("прежние редакции НК или закон о занятости не загружены")
    return c


@pytest.mark.parametrize("year", YEARS)
def test_past_rates_match_text(con, year):
    t = lambda a, p: store.get_past(con, "NK", a, part=p, edition=year)[0]["text"]
    table = " ".join(t("467", 2).split())
    assert "в пунктах 2 — 6" in table and "самозанят" not in table  # отдельной ставки для ИП не было
    assert "сто тысяч и более человек" in table
    assert "превышает сто миллионов сумов" in t("461", 3) and "12 процентов" in t("381", 1)
    assert "рассматриваются в качестве индивидуальных предпринимателей" in t("31", 2)
    assert "пятнадцатого числа месяца" in t("470", 4)
    assert "не менее одной базовой расчетной величины в месяц" in t("408", 2)


def test_past_years_four_percent():
    r = unregistered(1_100_000_000, date(2023, 1, 1), TODAY)
    assert {y: v[1] for y, v in r.past.items()} == {2023: 11_000_000, 2024: 11_000_000, 2025: 11_000_000}
    assert r.tax == 35_750_000 and 13_000_000 < r.tax_penya < 14_500_000


def test_small_year_is_income_tax_and_retail():
    r = unregistered(96_000_000, date(2025, 1, 1), TODAY)
    assert r.past[2025][:2] == (48_000_000, 5_760_000) and any("твёрдую" in x for x in r.lines)
    assert unregistered(480_000_000, date(2025, 1, 1), TODAY, kind="retail_other").past[2025][1] == 4_800_000


def test_before_2023_refused():
    with pytest.raises(ValueError):
        unregistered(10, date(2022, 12, 1), TODAY)


def test_citations(con):
    lines = [x for i in (1_100_000_000, 96_000_000) for x in unregistered(i, date(2023, 1, 1), TODAY).lines]
    assert check_answer(con, "\n".join(lines)).errors == []
    ok = "Регистрация [ЗЗан ст. 35 ч. 3], [АБТҚ 35-модда 3-қисм (uz)], [ПП4742 п. 3 ч. 5], [НК 467-модда 2-қисм таҳр. 01.01.2025 (uz)]"
    assert check_answer(con, ok).errors == []
    assert check_answer(con, "Ставка [НК ст. 467 ч. 2 ред. 01.01.2021]").errors


def test_search_does_not_mix_past(con):
    rows = search(con, "ставка налога с оборота для ИП", k=15)
    assert all("ONDATE" not in r["source_url"] for r in rows)
    assert ("BAND", "35") in {(r["code"], r["article"]) for r in search(con, "как зарегистрироваться самозанятым", k=8)}


def test_cli_past(con, capsys):
    assert cli.main(["past", "NK", "467", "01.01.2025"]) == 0
    assert "ПРЕЖНИЕ" in capsys.readouterr().out
    assert cli.main(["past", "NK", "1"]) == 1
