from datetime import date

import pytest

from src.core.tools.family import child_support

D = date(2026, 12, 16)  # МРОТ 1 360 000 с 01.09.2026


def test_shares_by_number_of_children():
    assert child_support(12_000_000, 1, D).amount == 3_000_000
    assert child_support(12_000_000, 2, D).amount == 4_000_000
    assert child_support(12_000_000, 4, D).amount == 6_000_000


def test_minimum_per_child_from_mrot():
    r = child_support(1_000_000, 2, D)
    assert r.amount == 2 * round(1_360_000 * 0.265)
    assert "меньше минимума" in r.warnings[0]


def test_bad_input():
    with pytest.raises(ValueError):
        child_support(1, 0, D)


def test_cites_match_text():
    from src.core.knowledge import store
    con = store.connect()
    if not store.get_part(con, "SK", "99", language="ru"):
        pytest.skip("СК не загружен")
    t1 = store.get_part(con, "SK", "99", 1, language="ru")[0]["text"]
    assert "одной четверти" in t1 and "одной трети" in t1 and "половины" in t1
    assert "26,5 процентов" in store.get_part(con, "SK", "99", 2, language="ru")[0]["text"]
