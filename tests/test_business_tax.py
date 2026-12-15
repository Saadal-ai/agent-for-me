"""Налоги бизнеса: арифметика и сверка ставок с текстом НК в базе."""
from pathlib import Path

import pytest

from src.core.tools import business_tax as bt

DB = Path("knowledge/laws/laws.sqlite")


def test_arithmetic():
    assert bt.turnover_tax(50_000_000).amount == 2_000_000
    assert bt.turnover_tax(50_000_000, category="ip_selfemployed").amount == 500_000
    c = bt.turnover_tax(10, year_income=1_200_000_000)
    assert "NK 462:7" in c.cites
    assert bt.vat(100_000_000, 7_000_000).amount == 5_000_000
    assert bt.vat(10_000_000, 2_000_000).amount == -800_000 and "NK 272:3" in bt.vat(10_000_000, 2_000_000).cites
    assert bt.vat_from_gross(112_000_000).amount == 12_000_000
    assert bt.profit_tax(200_000_000).amount == 30_000_000
    assert bt.profit_tax(100, category="bank").amount == 20
    assert bt.social_tax(40_000_000).amount == 4_800_000
    with pytest.raises(ValueError):
        bt.profit_tax(-1)


@pytest.mark.skipif(not DB.exists(), reason="нет базы законов")
def test_rates_match_law_text():
    from src.core.knowledge import store
    con = store.connect()
    t = lambda a, p: store.get_part(con, "NK", a, language="ru")[p - 1]["text"]
    assert "12 процентов" in t("258", 1)
    assert "один миллиард сумов" in t("461", 2)
    tt = t("467", 2)
    assert "Налогоплательщики всех отраслей экономики, за исключением предусмотренных в пунктах 2 — 54" in tt
    assert tt.rstrip().endswith("Индивидуальные предприниматели и самозанятые лица1")
    pt = t("337", 2)
    assert pt.rstrip().endswith("Остальные налогоплательщики, за исключением указанных в пунктах 1 — 1115")
    assert "Банки 20" in pt and "дивидендов5" in pt
    st = t("405", 2)
    assert "пунктах 2 — 4 12" in st and "Бюджетные организации 25" in st
    assert "двадцатого числа" in t("273", 1) and "пятнадцатого числа" in t("470", 4)
    assert "двадцатого числа" in t("339", 6) and "1 марта" in t("339", 7)
    assert "1,5 процента" in t("415", 1) and "3 процентов" in t("415", 2) and "0,7 процента" in t("415", 3)
    assert "три миллиона пятьсот тридцать тысяч" in t("412", 5)
    assert "два миллиона триста пятьдесят тысяч" in t("412", 6)
    assert "один миллион триста девяносто тысяч" in t("412", 7)
    assert "20 числа третьего месяца" in t("417", 7) and "10 числа каждого месяца" in t("417", 8)
