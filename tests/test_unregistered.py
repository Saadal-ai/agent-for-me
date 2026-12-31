"""Расчёт за работу без регистрации: суммы, пороги, сверка с текстом закона."""
from datetime import date

import pytest

from src import cli
from src.core.knowledge import store
from src.core.tools.unregistered import unregistered
from src.core.verifier.citations import CITE_RE, check_answer

START, TODAY = date(2026, 1, 1), date(2026, 12, 25)


def test_cakes_example():
    r = unregistered(340_000_000, START, TODAY, costs=180_000_000)
    assert (r.tax, r.tax_fine, r.criminal) == (3_400_000, 34_000_000, True)
    assert r.social == 8 * 412_000 + 4 * 440_000          # БРВ по месяцам: до и после 01.09.2026
    assert 0 < r.tax_penya < r.tax
    text = "\n".join(r.lines)
    assert "УГОЛОВНЫЙ РИСК" in text and "132 000 000" in text and "160 000 000 сум (364 БРВ)" in text


@pytest.mark.parametrize("brv,fine,criminal", [
    (99, (5, 7), False), (100, (7, 10), False), (300, (10, 50), False), (499, (10, 50), False), (500, (10, 50), True),
])
def test_thresholds(brv, fine, criminal):
    r = unregistered(brv * 440_000, START, TODAY)
    assert r.admin_fine == (fine[0] * 440_000, fine[1] * 440_000)
    assert r.criminal is criminal


def test_small_income_and_current_month():
    r = unregistered(5_000_000, date(2026, 12, 1), TODAY)
    assert r.tax_fine == 1_000_000 and r.tax_penya == 0  # минимум штрафа; срок уплаты за декабрь ещё не наступил


@pytest.mark.parametrize("income,start,costs", [(0, START, 0), (10, date(2022, 6, 1), 0), (10, START, 11), (10, date(2027, 1, 1), 0)])
def test_refuses_what_it_cannot_count(income, start, costs):
    with pytest.raises(ValueError):
        unregistered(income, start, TODAY, costs=costs)


def test_over_a_billion_is_flagged():
    assert any("доход за 2026 год больше" in x for x in unregistered(5_000_000_000, START, TODAY).lines)
    # ЗРУ-1216: предел 12 000 БРВ с 01.06.2026, но превышение 1 млрд до июня считали по-старому
    assert any("меньше нового предела 4 944 000 000" in x for x in unregistered(1_100_000_000, START, TODAY).lines)


@pytest.fixture(scope="module")
def con():
    c = store.connect()
    if not store.get_part(c, "NK", "219", 10) or not store.get_part(c, "UK", "188", 2):
        pytest.skip("НК или УК не загружен")
    return c


def test_numbers_match_law_text(con):
    t = lambda code, a, p: store.get_part(con, code, a, p, language="ru")[0]["text"]
    assert "десяти процентов доходов" in t("NK", "219", 10) and "не менее одного миллиона" in t("NK", "219", 10)
    assert "не менее одной базовой расчетной величины в месяц" in t("NK", "408", 2)
    assert "в два раза" in t("NK", "218", 4) and "десятидневный" in t("NK", "218", 4)
    assert "от пяти до семи" in t("KoAP", "176", 2) and "от семи до десяти" in t("KoAP", "176", 4)
    assert "от десяти до пятидесяти" in t("KoAP", "176", 6)
    assert "от трехсот до шестисот" in t("UK", "188", 2)
    assert "от ста до трехсот" in t("UK", "терм", 19) and "от трехсот до пятисот" in t("UK", "терм", 25)
    assert "равный пятистам" in t("UK", "терм", 36)


@pytest.mark.parametrize("income", [340_000_000, 30_000_000, 1_100_000_000])
def test_every_citation_exists(con, income):
    lines = unregistered(income, START, TODAY, costs=10).lines
    assert sum(len(CITE_RE.findall(x)) for x in lines) >= 9
    assert check_answer(con, "\n".join(lines)).errors == []


def test_cli(capsys):
    assert cli.main(["calc", "unregistered", "340000000", "01.01.2026", "--date", "25.12.2026"]) == 0
    assert "3 400 000 сум" in capsys.readouterr().out
    assert cli.main(["calc", "unregistered", "1", "01.01.2022", "--date", "25.12.2026"]) == 1
    assert "Не посчитано" in capsys.readouterr().out
