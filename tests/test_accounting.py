import pytest

from src.core.tools.accounting import depreciation


def test_straight_line_sums_to_base_and_cites_39():
    r = depreciation(120_000_000, 5, salvage=20_000_000)
    assert r.amount == 20_000_000
    assert sum(x for _, x in r.schedule) == 100_000_000
    assert "NSBU5 39:5" in r.cites


def test_straight_rounding_goes_to_last_year():
    r = depreciation(100, 3)
    assert [x for _, x in r.schedule] == [33, 33, 34]


def test_sum_of_years():
    r = depreciation(16_000_000, 5, method="sum_of_years", salvage=1_000_000, year=2)
    assert r.amount == 4_000_000  # 15 млн × 4/15
    assert sum(x for _, x in r.schedule) == 15_000_000


def test_double_declining_ignores_salvage_in_base_and_stops_at_salvage():
    r = depreciation(10_000_000, 4, method="double_declining", salvage=1_000_000)
    xs = [x for _, x in r.schedule]
    assert xs[:2] == [5_000_000, 2_500_000]  # ставка 50% от остаточной, ликвидационная не вычитается (п. 41 ч. 2)
    assert 10_000_000 - sum(xs) >= 1_000_000  # не ниже ликвидационной (п. 41 ч. 4)


def test_production_method():
    r = depreciation(50_000_000, 5, method="production", units_total=100_000, units_year=30_000)
    assert r.amount == 15_000_000


def test_bad_input():
    with pytest.raises(ValueError):
        depreciation(100, 5, salvage=100)
    with pytest.raises(ValueError):
        depreciation(100, 5, method="production")


def test_cites_point_to_matching_text():
    from src.core.knowledge import store
    con = store.connect()
    if not store.get_part(con, "NSBU5", "39", language="uz"):
        pytest.skip("НСБУ 5 не загружен")
    t = lambda a, p: store.get_part(con, "NSBU5", a, p, language="uz")[0]["text"]
    assert "тўғри чизиқли" in t("39", 2)
    assert "фойдали хизмат муддати" in t("39", 5)
    assert "ишлаб чиқариш қуввати" in t("39", 8)
    assert "тугатиш қиймати бошланғич" in t("41", 2)
    assert "тугатиш қийматига тенг" in t("41", 4)
    assert "йиллари сони йиғиндиси" in t("42", 2)
    assert "амортизацияланадиган қиймат" in t("3", 3)
    for method in ("straight", "sum_of_years", "double_declining"):
        for c in depreciation(1000, 4, method=method).cites:
            code, ap = c.split(" ")
            a, p = ap.split(":")
            assert store.get_part(con, code, a, int(p), language="uz"), c


from src.core.tools.accounting import inventory_cost

LOTS = [(100, 5_000), (200, 5_500), (100, 6_000)]


def test_inventory_fifo():
    r = inventory_cost(LOTS, 250)
    assert r.amount == 100 * 5_000 + 150 * 5_500
    assert r.schedule[0][1] == 50 * 5_500 + 100 * 6_000
    assert "NSBU4 66:1" in r.cites


def test_inventory_aveco():
    r = inventory_cost(LOTS, 250, method="aveco")
    assert r.amount == round(250 * 2_200_000 / 400)
    assert "NSBU4 65:2" in r.cites


def test_inventory_bad():
    with pytest.raises(ValueError):
        inventory_cost(LOTS, 500)


def test_inventory_cites_match_text():
    from src.core.knowledge import store
    con = store.connect()
    if not store.get_part(con, "NSBU4", "66", language="uz"):
        pytest.skip("НСБУ 4 не загружен")
    t = lambda a, p: store.get_part(con, "NSBU4", a, p, language="uz")[0]["text"]
    assert "ФИФО" in t("66", 1) and "биринчи навбатда" in t("66", 1)
    assert "умумий миқдорига бўлиш" in t("65", 2)
    assert "фақат бир усули" in t("63", 1)
