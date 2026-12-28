"""Прежние редакции НК (2023–2025), закон о занятости и ПП-4742 (28.12.2026)."""
from datetime import date

import pytest

from src import cli
from src.core.knowledge import store
from src.core.retrieval.search import search
from src.core.tools.brv import brv_on
from src.core.tools.personal_tax import penya
from src.core.tools.unregistered import FIXED, unregistered
from src.core.verifier.citations import check_answer

TODAY = date(2026, 12, 28)
YEARS = ("01.01.2023", "01.01.2024", "01.01.2025")


@pytest.fixture(scope="module")
def con():
    c = store.connect()
    if not all("462" in store.past_loaded(c).get(("NK", l, y), ()) for l in ("ru", "uz") for y in YEARS) or ("BAND", "ru") not in store.loaded_acts(c):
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
    # 4% только с превышения 100 млн, молчание ИП значило твёрдую сумму
    assert "сто миллионов сумов переходят на уплату налога с оборота с суммы превышения" in t("462", 3)
    assert "согласием уплачивать налог в фиксированном размере" in t("385", 14)
    assert "ошиб кетган суммасидан" in store.get_past(con, "NK", "462", part=3, edition=year, language="uz")[0]["text"]


@pytest.mark.parametrize("year", YEARS)
def test_fixed_sums_match_text(con, year):
    text = "".join(store.get_past(con, "NK", "383", part=2, edition=year)[0]["text"].split())
    for cols in FIXED[int(year[-4:])].values():
        for lo, hi in cols:
            assert str(lo) in text and str(hi) in text


def test_past_years_four_percent_of_excess():
    r = unregistered(1_100_000_000, date(2023, 1, 1), TODAY)
    # (275 - 100) млн * 4% = 7 млн и твёрдая сумма за 5 месяцев
    assert {y: v[1:3] for y, v in r.past.items()} == {
        2023: (7_275_000, 8_375_000), 2024: (7_300_000, 8_512_500), 2025: (7_325_000, 8_650_000)}
    assert r.tax == 28_287_500 and 9_500_000 < r.tax_penya < 10_500_000


def test_place_narrows_fixed_sum():
    r = unregistered(1_100_000_000, date(2023, 1, 1), TODAY, place="tashkent")
    assert r.past[2024][1:3] == (8_512_500, 8_512_500)
    with pytest.raises(ValueError):
        unregistered(10, date(2025, 1, 1), TODAY, place="moon")


def test_small_year_is_income_tax_and_retail():
    r = unregistered(96_000_000, date(2025, 1, 1), TODAY)
    assert r.past[2025][:3] == (48_000_000, 780_000, 3_960_000) and any("5 760 000" in x for x in r.lines)
    assert unregistered(480_000_000, date(2025, 1, 1), TODAY, kind="retail_other").past[2025][1:3] == (4_125_000, 7_800_000)


def test_social_tax_by_year():
    r = unregistered(1_100_000_000, date(2023, 1, 1), TODAY)
    # 2023: 4 × 300 000 + 7 × 330 000 + 340 000; 2024: 9 × 340 000 + 3 × 375 000; 2025: 7 × 375 000 + 5 × 412 000
    assert r.social == 3_850_000 + 4_185_000 + 4_685_000 + 5_056_000
    assert any("2023: 3 850 000; 2024: 4 185 000; 2025: 4 685 000" in x for x in r.lines)


def test_brv_history():
    got = [brv_on(d).value for d in (date(2023, 4, 30), date(2023, 5, 1), date(2023, 12, 1), date(2024, 9, 30), date(2024, 10, 1), date(2025, 8, 1))]
    assert got == [300_000, 330_000, 340_000, 340_000, 375_000, 412_000]


def test_penya_uses_old_rates():
    # один день при 14% и один при 13,5%: 26.07.2024 ставка сменилась
    r = penya(300_000_000, date(2024, 7, 24), date(2024, 7, 26))
    assert r.amount == 140_000 + 135_000 and any("не сверена" in w for w in r.warnings)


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
