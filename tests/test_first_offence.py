"""Штраф назван, а об освобождении нарушившего впервые ни слова: check напоминает."""
import pytest

from src.core.knowledge import first_offence, store


@pytest.fixture(scope="module")
def con():
    c = store.connect()
    if not store.get_part(c, "KoAP", "176", 7):
        pytest.skip("КоАП не загружен")
    return c


def test_reminds_only_when_silent(con):
    cited = [("KoAP", "176", 2)]
    assert "ч. 7" in first_offence.missing_in_answer(con, "Штраф 5–7 БРВ.", cited)[0]
    assert not first_offence.missing_in_answer(con, "Штраф 5–7 БРВ, но в первый раз освободят.", cited)
    assert not first_offence.missing_in_answer(con, "Биринчи марта бўлса, озод қилинади.", cited)
    assert not first_offence.missing_in_answer(con, "Штраф.", cited + [("KoAP", "176", "7")])  # в ссылках ответа часть это строка
    assert not first_offence.missing_in_answer(con, "Штраф.", [("KoAP", "125", 1), ("GRK", "235", 4)])


def test_other_exemptions_are_not_first_offence(con):
    assert first_offence.exemption(con, "KoAP", "315") is None  # «обжаловавшее… освобождается от уплаты пошлины»
