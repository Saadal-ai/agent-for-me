"""Налоговое право: граница «норма против расчёта» в дирижёре и ссылки [НК ...]."""
from src.core.conductor import TAX_CALC_RE, TAX_LEGAL_RE, TAX_WORD_RE, URGENT_RE, WITHHOLD_RE
from src.core.verifier.citations import CITE_RE, CODE_ALIASES


def _tax_legal(t: str) -> bool:
    return bool(TAX_WORD_RE.search(t) and TAX_LEGAL_RE.search(t) and not TAX_CALC_RE.search(t))


def test_tax_legal_vs_calc():
    assert _tax_legal("Налоговая хочет оштрафовать за неуплату налога пятилетней давности")
    assert _tax_legal("Soliq bo'yicha penya nima va qachondan hisoblanadi?")
    assert not _tax_legal("Посчитай, сколько налога платить с продажи машины")
    assert not _tax_legal("Какая ставка НДФЛ и как заполнить декларацию?")


def test_withhold_is_not_detention():
    t = "Ish beruvchi oyligimdan ortiqcha soliq ushlab qoldi"
    assert URGENT_RE.search(t) and WITHHOLD_RE.search(t)
    assert not WITHHOLD_RE.search("Meni militsiya ushlab qoldi")


def test_nk_citation():
    m = CITE_RE.search("[NK 217-modda 1-qism (uz)]")
    assert m and CODE_ALIASES[m.group("code").lower()] == "NK"
    assert CITE_RE.search("[НК ст. 218 ч. 4]")


def test_ndfl_mortgage_relief_is_personal_tax():
    from src.core.conductor import route
    from src.core.knowledge import store
    con = store.connect()
    r = route(con, "В 2026 году я направил из зарплаты 120 млн сумов на погашение ипотеки. Сколько НДФЛ с суммы сверх льготы?")
    assert (r.agent, r.domain) == ("finance", "personal_tax")
    r2 = route(con, "Как взять ипотеку на квартиру?")
    assert r2.agent == "none"


def test_legal_land_tax_goes_to_finance():
    from src.core.conductor import route
    from src.core.knowledge import store
    con = store.connect()
    for q in ["Наше ООО платит налог с оборота, участок 2000 кв. м в Ташкенте, 3 зона. Сколько земельного налога за год и когда платить?",
              "Samarqanddagi MChJ 1 gektar yerga ega, QQS to'lovchi. Yuridik shaxsning yer solig'i qancha?",
              "Фирма строит здание на участке 2000 кв. м в Ташкенте (3 зона), стройка не закончена в нормативный срок. Какой земельный налог?"]:
        r = route(con, q)
        assert (r.agent, r.domain) == ("finance", "business_tax"), q
