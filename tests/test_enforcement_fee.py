"""Исполнительский сбор (29.12.2026): Положение к ПП-722, ставки в редакции УП-6118."""
import pytest

from src.core.knowledge import store, topic_norms
from src.core.retrieval.search import search
from src.core.verifier.citations import check_answer


@pytest.fixture(scope="module")
def con():
    c = store.connect()
    if not {("SBOR", "ru"), ("SBOR", "uz")} <= store.loaded_acts(c):
        pytest.skip("SBOR не загружен")
    return c


@pytest.mark.parametrize("cite", ["[ПП722 п. 3 ч. 2]", "[ПҚ722 3-банд 2-қисм (uz)]", "[PQ722 3-band 2-qism (uz)]"])
def test_citations(con, cite):
    r = check_answer(con, f"Сбор 5 процентов {cite} [T1].")
    assert [c["code"] for c in r.citations] == ["SBOR"] and r.ok


def test_rates(con):
    text = store.get_part(con, "SBOR", "3", "2", language="ru")
    assert "5 процентов" in str(text if isinstance(text, str) else [dict(x) for x in (text if isinstance(text, list) else [text])])


@pytest.mark.parametrize("q", [
    "исполнительский сбор сколько процентов",
    "пристав насчитал сбор 10 процентов, как вернуть лишнее",
    "MIB ijrochisi yig'im oldi, necha foiz bo'lishi kerak",
])
def test_search(con, q):
    assert ("SBOR", "3") in {(h["code"], str(h["article"])) for h in search(con, q, k=15)}


@pytest.mark.parametrize("q", ["какой сбор за регистрацию фирмы", "утилизационный сбор за машину"])
def test_other_fees_do_not_fire(q):
    assert not any("исполнительский сбор" in t.what for t in topic_norms.load() if t.matches(q))
