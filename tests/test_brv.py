from datetime import date

import pytest

from src.core.tools.brv import BRV, brv_on, fine_in_sum

ROWS = [BRV(412000, date(2025, 8, 1), "t", "", False), BRV(440000, date(2026, 9, 1), "t", "", False)]


def test_brv_on_date_uses_edition_of_the_day():
    assert brv_on(date(2026, 8, 31), ROWS).value == 412000
    assert brv_on(date(2026, 9, 1), ROWS).value == 440000


def test_fine_in_sum():
    total, b = fine_in_sum(5, date(2026, 9, 15), ROWS)
    assert total == 2_200_000 and not b.verified


def test_no_value_before_first_row():
    with pytest.raises(LookupError):
        brv_on(date(2020, 1, 1), ROWS)
