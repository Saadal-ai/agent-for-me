"""Нормы, о которых бот раньше писал «в базе нет» (29.12.2026)."""
import pytest

from src.core.knowledge import store
from src.core.retrieval.search import search
from src.core.verifier.citations import check_answer


@pytest.fixture(scope="module")
def con():
    c = store.connect()
    if not {("MPOT", "uz"), ("SHNG", "uz"), ("OSAGP", "ru"), ("ZAGS", "ru"), ("VALR", "ru")} <= store.loaded_acts(c):
        pytest.skip("новые акты не загружены")
    if not c.execute("select 1 from fragments where code='KOMU1' and article='прил1'").fetchone():
        pytest.skip("приложение KOMU1 не загружено: load_lexuz.py --code KOMU1")
    return c


@pytest.mark.parametrize("cite, code", [
    ("[ЦБ3384 п. 35 ч. 1 (uz)]", "MPOT"), ("[MB3384 35-band 1-qism (uz)]", "MPOT"),
    ("[ШНҚ207 п. 100 ч. 1 (uz)]", "SHNG"), ("[ПКМ141 п. 1 ч. 2]", "OSAGP"),
    ("[ПКМ550 п. 149 ч. 1]", "ZAGS"), ("[ЗВР ст. 9 ч. 3]", "VALR"),
    ("[ПКУ1 прил. 1 ч. 9]", "KOMU1"), ("[ЦБ3030 п. 33 ч. 6 (uz)]", "BPOT"),
])
def test_citations(con, cite, code):
    r = check_answer(con, f"Есть правило {cite} [T1].")
    assert [c["code"] for c in r.citations] == [code] and r.ok


@pytest.mark.parametrize("q, norm", [
    ("МФО звонит мне ночью из-за долга по микрозайму, это законно?", ("MPOT", "35")),
    ("на сколько метров дом должен отступать от забора соседа", ("SHNG", "100")),
    ("какая страховая сумма по ОСАГО", ("OSAGP", "1")),
    ("можно ли в магазине ставить цены в долларах", ("VALR", "9")),
    ("как поменять фамилию в ЗАГСе", ("ZAGS", "149")),
    ("холодные батареи, дома 16 градусов, хочу перерасчёт", ("KOMU1", "прил1")),
])
def test_search(con, q, norm):
    assert norm in {(h["code"], str(h["article"])) for h in search(con, q, k=15)}


def test_heating_discount_table(con):
    t = con.execute("select text from fragments where code='KOMU1' and article='прил1' and language='ru' and part=9").fetchone()[0]
    assert "0,15 процента" in t and "за каждый градус" in t


@pytest.mark.parametrize("q", ["сколько долларов можно вывезти без декларации", "chet elga qancha dollar olib chiqsa bo'ladi",
                               "чет элга қанча нақд пул олиб чиқиш мумкин"])
def test_cash_export(con, q):
    if ("NAQD", "ru") not in store.loaded_acts(con):
        pytest.skip("NAQD не загружен")
    assert ("NAQD", "5") in {(h["code"], str(h["article"])) for h in search(con, q, k=15)}
    assert check_answer(con, "Есть правило [ПНВ п. 5 ч. 2] [T1] и [НВҚ 3-банд 1-қисм (uz)] [T1].").ok


def test_company_registration_is_not_cash_rules(con):
    assert [c["code"] for c in check_answer(con, "Есть [ПКМ66 п. 1 ч. 1] [T1].").citations] == ["REGB"]


NEW_ACTS = [
    ("BNAL", "2", "можно ли купить квартиру за наличные", "Есть [УП246 п. 2 ч. 7] [T1] и [ПФ246 2-банд 7-қисм (uz)] [T1]."),
    ("BNAL", "2", "kvartirani naqd pulga sotib olsa bo'ladimi", "Есть [УП246 п. 2 ч. 9] [T1]."),
    ("MROT", "3", "какая сейчас минимальная зарплата", "Есть [УП115 п. 3 ч. 4] [T1]."),
    ("LEKV", "5", "сколько таблеток можно взять с собой за границу", "Есть [ПКМ191 п. 5 ч. 2] [T1]."),
    ("BYUP", "9", "нет денег на адвоката, положен ли бесплатный", "Есть [ЗЮП ст. 9 ч. 2] [T1]."),
    ("BYUP", "9", "бепул адвокат олиш мумкинми", "Есть [ЮЁҚ 9-модда 2-қисм (uz)] [T1]."),
    ("PROV", "4", "пришли с проверкой в мой магазин, могу ли не пустить", "Есть [ПП374 п. 4 ч. 9] [T1]."),
    ("GSPD", "39", "правда ли, что новый бизнес первые три года не проверяют", "Есть [ЗГСП ст. 39 ч. 3] [T1] и [ТФЭҚ 39-модда 3-қисм (uz)] [T1]."),
    ("GSPD", "42", "инспектор грозит закрыть моё кафе, может ли он без суда", "Есть [ЗГСП ст. 42 ч. 4] [T1]."),
    ("BIZH", "5", "пришли с проверкой в магазин и не отсканировали QR-код", "Есть [УП63 п. 5 ч. 8] [T1] и [ПФ63 5-банд 8-қисм (uz)] [T1]."),
    ("MINSK", "53", "как исполнить решение нашего суда об алиментах в России", "Есть [МК93 ст. 53 ч. 1] [T1]."),
    ("GSL", "13", "может ли госслужащий открыть бизнес", "Есть [ЗГГС ст. 13 ч. 4] [T1]."),
    ("ADV", "7^1", "сколько дней дают на ответ на запрос адвоката", "Есть [ЗАдв ст. 7^1 ч. 2] [T1]."),
    ("MEDI", "29^1", "как исполняется медиативное соглашение", "Есть [ЗМед ст. 29^1 ч. 1] [T1]."),
    ("PISH", "14", "пеку торты дома на продажу, нужен ли сертификат и какие санитарные требования", "Есть [ЗПищ ст. 14 ч. 4] [T1]."),
]


@pytest.mark.parametrize("code,art,q,cite", NEW_ACTS)
def test_acts_for_old_answers(con, code, art, q, cite):
    if (code, "ru") not in store.loaded_acts(con):
        pytest.skip(f"{code} не загружен")
    assert (code, art) in {(h["code"], str(h["article"])) for h in search(con, q, k=15)}
    res = check_answer(con, cite)
    assert res.ok, res
    assert {c["code"] for c in res.citations} == {code}


def test_minsk_articles_match_in_both_languages(con):
    """В русском тексте индекс «22^1» потерян, в узбекском ст. 57 подписана как 56."""
    if ("MINSK", "uz") not in store.loaded_acts(con):
        pytest.skip("MINSK не загружен")
    arts = {l: {r[0] for r in con.execute("select distinct article from fragments where code='MINSK' and language=?", (l,))}
            for l in ("ru", "uz")}
    assert arts["ru"] == arts["uz"] and {"22^1", "57", "61^2"} <= arts["ru"]


def test_business_guarantees_are_current_edition(con):
    """Страница 4177 хранит редакцию до 2012 года с запретом на проверки первые три года."""
    if ("GSPD", "ru") not in store.loaded_acts(con):
        pytest.skip("GSPD не загружен")
    text = " ".join(r[0] for r in con.execute("select text from fragments where code='GSPD' and article='39' and language='ru'"))
    assert "Анализ риска" in text and "первых трех лет" not in text


def test_loader_rejects_replaced_edition():
    """lex.uz помечает страницу прежней редакции; действующий текст лежит в законе, который её утвердил."""
    from scripts.load_lexuz import REPLACED_RE
    assert REPLACED_RE.search('<div class="act_warning">\n   Акт изложен в новой редакции\n </div>')
    assert REPLACED_RE.search('<div class="act_warning"> Ҳужжат янги таҳрирда қабул қилинган</div>')
    assert not REPLACED_RE.search("<p>Акт изложен в новой редакции</p>")


def test_appeals_law_is_current_edition(con):
    if ("OBR", "ru") not in store.loaded_acts(con):
        pytest.skip("OBR не загружен")
    row = con.execute("select text from fragments where code='OBR' and article='28' and part=1 and language='ru'").fetchone()
    assert row and "пятнадцати дней" in row[0]
    assert check_answer(con, "Срок [ЗОО ст. 28 ч. 1] [T1] и [ЗОО 28-модда 1-қисм (uz)] [T1].").ok
