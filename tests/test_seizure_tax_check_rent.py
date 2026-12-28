"""Акты от 28.12.2026: налоговая проверка (ПКМ № 1), учёт договоров аренды (ПКМ № 150), вещи под защитой от взыскания (ПКМ № 110)."""
import pytest

from src.core.knowledge import store, topic_norms
from src.core.retrieval.search import search
from src.core.verifier.citations import check_answer


@pytest.fixture(scope="module")
def con():
    c = store.connect()
    if not {("NTEK", "uz"), ("ARIJ", "uz"), ("NEVZ", "ru"), ("NEVZ", "uz")} <= store.loaded_acts(c):
        pytest.skip("акты не загружены")
    return c


@pytest.mark.parametrize("cite, code", [
    ("[ПКМ1 п. 82 ч. 2 (uz)]", "NTEK"), ("[ВМҚ1 82-банд 2-қисм (uz)]", "NTEK"),
    ("[ПКМ150 п. 7 ч. 1 (uz)]", "ARIJ"), ("[ВМҚ150 10^1-банд 1-қисм (uz)]", "ARIJ"),
    ("[ПКМ110 п. 2 ч. 4]", "NEVZ"), ("[ВМҚ110 2-банд 4-қисм (uz)]", "NEVZ"),
    ("[ПКМ3 п. 22 ч. 1 (uz)]", "ORDER"),
])
def test_citations(con, cite, code):
    r = check_answer(con, f"Есть правило {cite} [T1].")
    assert [c["code"] for c in r.citations] == [code]


@pytest.mark.parametrize("code, art, part, words", [
    ("NTEK", "59", 3, "Давлат рўйхатидан ўтмасдан"), ("NTEK", "80", 1, "мажбурий фойдаланиш"),
    ("NTEK", "82", 2, "бир нусхаси солиқ тўловчига"), ("NTEK", "84", 1, "қайтарилади"),
    ("ARIJ", "7", 1, "уч кундан кечиктирмай"), ("ARIJ", "10", 3, "5 кун муддатда"),
    ("NEVZ", "2", 4, "битта стол, битта шкаф"),
])
def test_norms_used_in_playbook(con, code, art, part, words):
    assert words in store.get_part(con, code, art, part, language="uz")[0]["text"]


def test_fridge_and_tv_are_not_in_the_list(con):
    text = " ".join(r[0] for r in con.execute("select text from fragments where code='NEVZ'")).lower()
    assert not any(w in text for w in ("холодильник", "телевизор", "стиральн", "музлаткич"))


@pytest.mark.parametrize("q, language, want", [
    ("Из налоговой сделали контрольную закупку, копию протокола не дали", "ru", ("NTEK", "82")),
    ("Приставы описывают имущество, какие вещи нельзя забрать", "ru", ("NEVZ", "2")),
    ("Kvartiramni ijaraga beraman, shartnomani soliqda qanday hisobga qo'yaman", "uz", ("ARIJ", "7")),
])
def test_everyday_questions(con, q, language, want):
    assert want in {(r["code"], r["article"]) for r in search(con, q, language=language, k=9)}


@pytest.mark.parametrize("q", ["какой налог с продажи квартиры", "из налоговой пришло письмо о долге по налогу",
                               "снимаю квартиру, хозяин выгоняет", "сдаю магазин в аренду, арендатор не платит"])
def test_other_topics_stay_quiet(con, q):
    codes = {"NTEK", "ARIJ", "NEVZ"}
    assert not [n for n in topic_norms.for_question(q) if n[0] in codes]


def test_flat_sale_tax_does_not_bring_rent_rules(con):
    assert "ARIJ" not in {r["code"] for r in search(con, "какой налог с продажи квартиры", language="ru", k=9)}
