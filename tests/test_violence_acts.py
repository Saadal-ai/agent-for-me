"""Защита от насилия (25.12.2026): ЗРУ-561, ЗРУ-996, ПКМ № 3: ссылки, поиск, справочник телефонов."""
import pytest

from src.core.knowledge import store
from src.core.retrieval.search import CHILD_VIOLENCE_RE, FAMILY_HIT_RE, NARROW_ACTS, search
from src.core.tools import practical
from src.core.verifier.citations import check_answer


@pytest.fixture(scope="module")
def con():
    c = store.connect()
    if not {("ZHEN", "ru"), ("ORDER", "uz"), ("DETNAS", "ru")} <= store.loaded_acts(c):
        pytest.skip("законы о защите от насилия не загружены")
    return c


def _found(con, q, language="ru"):
    return {(r["code"], r["article"]) for r in search(con, q, language=language, k=15)}


@pytest.mark.parametrize("cite, code", [
    ("[ЗЗЖН ст. 23 ч. 4]", "ZHEN"), ("[ХҚТЗ 23-модда 4-қисм (uz)]", "ZHEN"),
    ("[ПКМ3 п. 15 ч. 1 (uz)]", "ORDER"), ("[ЗЗДНас ст. 32 ч. 6]", "DETNAS"), ("[БЗҲҚ 32-модда 6-қисм (uz)]", "DETNAS"),
])
def test_citations(con, cite, code):
    r = check_answer(con, f"Ордер выдают органы внутренних дел {cite} [T1].")
    assert [c["code"] for c in r.citations] == [code]


def test_pkm3_does_not_catch_longer_numbers(con):
    r = check_answer(con, "Движение разрешено [ПКМ318 п. 2 ч. 2 (uz)] [T1].")
    assert [c["code"] for c in r.citations] == ["KM318"]


@pytest.mark.parametrize("q, language, want", [
    ("муж бьёт меня, что делать", "ru", {("ZHEN", "23"), ("KoAP", "59^2"), ("UK", "126^1")}),
    ("erim meni uradi, nima qilsam bo'ladi", "uz", {("ZHEN", "23"), ("KoAP", "59^2")}),
    ("учитель ударил школьника", "ru", {("DETNAS", "27"), ("KoAP", "47"), ("TK", "161")}),
    ("o'qituvchi bolamni urdi", "uz", {("KoAP", "47"), ("DETNAS", "27")}),
    ("начальник домогается меня на работе", "ru", {("KoAP", "41^1")}),
    ("охранный ордер закончился, как продлить", "ru", {("ZHEN", "23^1")}),
    ("himoya orderi necha kunga beriladi", "uz", {("ORDER", "15"), ("ZHEN", "23")}),
])
def test_everyday_questions(con, q, language, want):
    assert want <= _found(con, q, language)


def test_electric_shock_is_not_violence(con):
    assert ("UK", "126^1") not in _found(con, "брат получил удар током на работе")


def test_order_question_is_not_about_guards():
    assert not NARROW_ACTS["OHR"].search("как получить охранный ордер")
    assert NARROW_ACTS["OHR"].search("охранник не пускает в магазин")
    assert not FAMILY_HIT_RE.search("меня уволили, пока муж был в отпуске")
    assert not CHILD_VIOLENCE_RE.search("пособие на ребёнка до 3 лет")


def test_phones_have_sources():
    keys = {f["key"]: f for f in practical.find("насилие")}
    assert {"violence_1146", "violence_102"} <= keys.keys()
    assert all(keys[k]["verified"] and "lex.uz" in keys[k]["source"] for k in ("violence_1146", "violence_102"))
