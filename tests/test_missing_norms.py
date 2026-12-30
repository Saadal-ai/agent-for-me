"""Нормы, о которых бот раньше писал «в базе нет» (29.12.2026)."""
import pytest

from src.core.knowledge import store
from src.core.retrieval.search import search
from src.core.verifier.citations import check_answer


@pytest.fixture(scope="module")
def con():
    c = store.connect()
    if not {("MPOT", "uz"), ("SHNG", "uz"), ("OSAGP", "ru"), ("ZAGS", "ru"), ("VALR", "ru")} <= store.loaded_acts(c):
        pytest.skip("новые акты не загружены")
    if not c.execute("select 1 from fragments where code='KOMU1' and article='прил1'").fetchone():
        pytest.skip("приложение KOMU1 не загружено: load_lexuz.py --code KOMU1")
    return c


@pytest.mark.parametrize("cite, code", [
    ("[ЦБ3384 п. 35 ч. 1 (uz)]", "MPOT"), ("[MB3384 35-band 1-qism (uz)]", "MPOT"),
    ("[ШНҚ207 п. 100 ч. 1 (uz)]", "SHNG"), ("[ПКМ141 п. 1 ч. 2]", "OSAGP"),
    ("[ПКМ550 п. 149 ч. 1]", "ZAGS"), ("[ЗВР ст. 9 ч. 3]", "VALR"),
    ("[ПКУ1 прил. 1 ч. 9]", "KOMU1"), ("[ЦБ3030 п. 33 ч. 6 (uz)]", "BPOT"),
])
def test_citations(con, cite, code):
    r = check_answer(con, f"Есть правило {cite} [T1].")
    assert [c["code"] for c in r.citations] == [code] and r.ok


@pytest.mark.parametrize("q, norm", [
    ("МФО звонит мне ночью из-за долга по микрозайму, это законно?", ("MPOT", "35")),
    ("на сколько метров дом должен отступать от забора соседа", ("SHNG", "100")),
    ("какая страховая сумма по ОСАГО", ("OSAGP", "1")),
    ("можно ли в магазине ставить цены в долларах", ("VALR", "9")),
    ("как поменять фамилию в ЗАГСе", ("ZAGS", "149")),
    ("холодные батареи, дома 16 градусов, хочу перерасчёт", ("KOMU1", "прил1")),
])
def test_search(con, q, norm):
    assert norm in {(h["code"], str(h["article"])) for h in search(con, q, k=15)}


def test_heating_discount_table(con):
    t = con.execute("select text from fragments where code='KOMU1' and article='прил1' and language='ru' and part=9").fetchone()[0]
    assert "0,15 процента" in t and "за каждый градус" in t


@pytest.mark.parametrize("q", ["сколько долларов можно вывезти без декларации", "chet elga qancha dollar olib chiqsa bo'ladi",
                               "чет элга қанча нақд пул олиб чиқиш мумкин"])
def test_cash_export(con, q):
    if ("NAQD", "ru") not in store.loaded_acts(con):
        pytest.skip("NAQD не загружен")
    assert ("NAQD", "5") in {(h["code"], str(h["article"])) for h in search(con, q, k=15)}
    assert check_answer(con, "Есть правило [ПНВ п. 5 ч. 2] [T1] и [НВҚ 3-банд 1-қисм (uz)] [T1].").ok


def test_company_registration_is_not_cash_rules(con):
    assert [c["code"] for c in check_answer(con, "Есть [ПКМ66 п. 1 ч. 1] [T1].").citations] == ["REGB"]
