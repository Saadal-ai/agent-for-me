"""Детское пособие и возврат лишнего штрафа (29.12.2026): ПКМ № 35, Инструкция № 2771."""
import pytest

from src.core.knowledge import store, topic_norms
from src.core.retrieval.search import search
from src.core.verifier.citations import check_answer


@pytest.fixture(scope="module")
def con():
    c = store.connect()
    if not {("DETPOS", "uz"), ("KASB", "ru"), ("KASB", "uz")} <= store.loaded_acts(c):
        pytest.skip("DETPOS и KASB не загружены")
    return c


@pytest.mark.parametrize("cite, code", [
    ("[ПКМ35 п. 29 ч. 7 (uz)]", "DETPOS"), ("[VMQ35 29-band 7-qism (uz)]", "DETPOS"),
    ("[ИН2771 п. 34 ч. 1]", "KASB"), ("[YN2771 34-band 1-qism (uz)]", "KASB"),
])
def test_citations(con, cite, code):
    r = check_answer(con, f"Есть правило {cite} [T1].")
    assert [c["code"] for c in r.citations] == [code] and r.ok


@pytest.mark.parametrize("q, norm", [
    ("пристав снял с карты детское пособие за долг", ("DETPOS", "29")),
    ("банк снял детское пособие за просроченный кредит", ("BPOT", "33")),
    ("bank bolalar nafaqasini kredit qarziga yechib oldi", ("BPOT", "33")),
    ("оплатил штраф, а его сняли второй раз, как вернуть", ("NK", "105")),
    ("оплатил штраф, а его сняли второй раз, как вернуть", ("KASB", "34")),
    ("jarimani ikki marta yechib olishdi, qaytarishadimi", ("KASB", "34")),
])
def test_search(con, q, norm):
    assert norm in {(h["code"], str(h["article"])) for h in search(con, q, k=15)}


@pytest.mark.parametrize("q", ["второй раз нарушил, какой будет штраф", "как оформить детское пособие"])
def test_topics_do_not_fire(q):
    assert not [t.what for t in topic_norms.load() if t.matches(q) and ("дважды" in t.what or "детское пособие" in t.what)]
