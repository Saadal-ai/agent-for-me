"""Налоги бизнеса: арифметика и сверка ставок с текстом НК в базе."""
from pathlib import Path

import pytest

from src.core.tools import business_tax as bt

DB = Path("knowledge/laws/laws.sqlite")


def test_arithmetic():
    assert bt.turnover_tax(50_000_000).amount == 2_000_000
    assert bt.turnover_tax(50_000_000, category="ip_selfemployed").amount == 500_000
    c = bt.turnover_tax(10, year_income=6_000_000_000, year=2026)
    assert "NK 462:7 ред. 01.06.2026 (uz)" in c.cites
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


def test_legal_land_rates_match_law_text():
    from src.core.knowledge import store
    con = store.connect()
    if not store.get_part(con, "NK", "429", language="uz"):
        pytest.skip("НК не загружен")
    t = lambda a, p, lang="ru": store.get_part(con, "NK", a, language=lang)[p - 1]["text"]
    uz = t("429", 2, "uz").replace(" ", "")
    tash = "".join(f"{v:.1f}".replace(".", ",") for k, v in bt.LEGAL_LAND_RATES_HA.items() if k[-1].isdigit())
    assert "1зона2зона3зона4зона5зона" + tash in uz
    for name, key in [("Андижонвилояти", "andijan"), ("Сирдарёвилояти", "syrdarya"), ("Тошкентвилояти", "tashkent_region"),
                      ("Сурхондарёвилояти", "surkhandarya"), ("Хоразмвилояти", "khorezm")]:
        assert name + f"{bt.LEGAL_LAND_RATES_HA[key]:.1f}".replace(".", ",") in uz
    assert "удвоенным" in t("429", 25) and "четырехкратном" in t("429", 27)
    assert "20 числа третьего месяца" in t("432", 2) and "10 числа каждого месяца" in t("432", 3)
    assert "20 января" in t("431", 2) and "ставкам, установленным для уплаты земельного налога с юридических лиц" in t("437", 10)


def test_legal_land_tax():
    r = bt.legal_land_tax(2000, "tashkent_3", turnover_payer=True, year=2026)
    assert r.amount == 39_320_000 and [v for _, v in r.schedule] == [9_830_000] * 4
    assert bt.legal_land_tax(2000, "tashkent_3", unfinished=True, year=2026).amount == 78_640_000
    assert bt.legal_land_tax(2000, "tashkent_3", no_docs=True, year=2026).amount == 157_280_000
    m = bt.legal_land_tax(10_000, "samarkand", year=2026)  # 1 га × 51,8 млн
    assert m.amount == 51_800_000 and m.schedule[0] == ("до 20 января", 4_316_666)
    ind = bt.legal_land_tax(500, "fergana", individual_business=True, year=2026)
    assert ind.amount == 2_175_000 and [w for w, _ in ind.schedule] == ["до 15 апреля", "до 15 октября"]
    with pytest.raises(ValueError):
        bt.legal_land_tax(1, "mars")


def test_payroll_net_and_employer_cost():
    from src.core.tools.business_tax import payroll
    r = payroll(10_000_000)
    assert r.amount == 8_800_000
    sched = dict(r.schedule)
    assert sched["НДФЛ (удерживается из зарплаты)"] == 1_200_000
    assert sched["социальный налог (платит работодатель сверху)"] == 1_200_000
    assert sched["расходы работодателя всего"] == 11_200_000
    assert "NK 385:13" in r.cites
    assert payroll(10_000_000, category="budget").schedule[1][1] == 2_500_000


def test_payroll_inps_cite_text():
    from src.core.knowledge import store
    con = store.connect()
    rows = store.get_part(con, "NK", "385", 13, language="ru")
    if not rows:
        pytest.skip("НК не загружен")
    assert "накопительные пенсионные счета" in rows[0]["text"]
