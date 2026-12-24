"""Законы для бизнеса (23.12.2026): разбор таблиц приложений, ссылки, поиск."""
import re
from pathlib import Path

import pytest

from src.core.acquisition.lexuz_parse import _table_items, parse_act
from src.core.knowledge import store
from src.core.retrieval.search import search
from src.core.verifier.citations import check_answer

ROOT = Path(__file__).resolve().parents[1]
TABLE = """<div id="7"><table>
<tr><td>№</td><td><p>I. Работа без лицензии</p><p>Наименование</p></td><td>Штраф</td></tr>
<tr><td rowspan="2">1.</td><td rowspan="2">Образование</td><td>школа</td></tr>
<tr><td>вуз</td></tr>
<tr><td colspan="3">II. Работа без разрешения</td></tr>
<tr><td>1.</td><td>Перевозка</td><td>50</td></tr>
</table></div><div class="BY_DEFAULT lx_elem"><table><tr><td>чужая</td></tr></table>"""


def test_table_items_rowspan_and_sections():
    items = _table_items(TABLE, "7")
    assert items[1] == "I. Работа без лицензии | 1. | Образование | школа вуз"
    assert items[2] == "II. Работа без разрешения | 1. | Перевозка | 50"
    assert len(items) == 3  # таблица следующего блока не попала
    assert _table_items(TABLE, "8") == []


def test_article_heading_without_dot():
    def blk(cls, n, text):
        return f'<div class="{cls} lx_elem"><div name="{n}" id="{n}">{text}</div></div>'
    html = (blk("CLAUSE_DEFAULT", 1, "Статья 5 Фирменное наименование") + blk("ACT_TEXT", 2, "Текст")
            + blk("ACT_TEXT", 3, "Статья 6 Закона «О рекламе» применяется."))
    frags = parse_act(html, code="X", act_id="1", language="ru", source_url="", fetched_at="")
    assert [(f.article, f.part) for f in frags] == [("5", 1), ("5", 2)]  # ссылка в тексте не новая статья


@pytest.fixture(scope="module")
def con():
    c = store.connect()
    if not {("OOO", "ru"), ("LIC", "ru"), ("RAZR", "uz"), ("ENST", "ru")} <= store.loaded_acts(c):
        pytest.skip("законы для бизнеса не загружены")
    return c


def test_citations(con):
    r = check_answer(con, "[ЗООО ст. 42 ч. 5], [ЗЛРУ прил. 1 ч. 2], [ЗОР ст. 16 ч. 2], [ЗОК ст. 21 ч. 1], "
                          "[ЗКТ ст. 4 ч. 1], [ЗЭЦП ст. 4 ч. 1], [ЗДПБ ст. 25 ч. 1], [ПКМ971 п. 25 ч. 1], "
                          "[ПКМ86 прил. 20 ч. 8 (uz)], [ЗОО ст. 16 ч. 1]")
    assert r.ok, r.errors
    assert not check_answer(con, "[ЗООО ст. 999 ч. 1]").ok


def test_license_lists(con):
    fines = [store.get_part(con, "LIC", "прил4", n, language="ru")[0]["text"] for n in (2, 3)]
    assert all(t.startswith("I. ") for t in fines)  # видно, за что штраф
    assert "15 иш куни" in store.get_part(con, "RAZR", "прил20", 8, language="uz")[0]["text"]


@pytest.mark.parametrize("q,code", [
    ("партнёр не отдаёт мою долю, хочу выйти из ООО", "OOO"),
    ("какой штраф фирме за работу без лицензии", "LIC"),
    ("блогер рекламирует казино", "REKL"),
    ("сотрудник слил коммерческую тайну конкуренту", "TAYNA"),
    ("действителен ли договор, подписанный ЭЦП", "ECP"),
    ("поставщик просрочил поставку, какая пеня", "DOGB"),
])
def test_search(con, q, code):
    assert code in [h["code"] for h in search(con, q, k=8)]


@pytest.mark.parametrize("q,lang,code", [
    ("Хочу забрать свои деньги из бизнеса и уйти, партнёр против", "ru", "OOO"),
    ("Если моя фирма прогорит, у меня заберут квартиру за её долги?", "ru", "OOO"),  # «моя» стоп-слово
    ("менеджер унёс базу клиентов к конкурентам", "ru", "TAYNA"),
    ("нанять иностранного работника, какое разрешение нужно", "ru", "RAZR"),  # акт только на узбекском
    ("Oshxona ochmoqchiman, tunda ham ishlasin desam ruxsat kerakmi?", "uz", "LIC"),
])
def test_search_everyday_words(con, q, lang, code):
    assert code in [h["code"] for h in search(con, q, language=lang, k=8)]


def test_inheritance_share_is_not_company_share(con):
    assert "OOO" not in [h["code"] for h in search(con, "Otamdan qolgan uyda ulushim bor, meros qanday bo'linadi?", language="uz", k=8)]


def test_work_accident_citations(con):
    r = check_answer(con, "[ПКМ505 п. 2 ч. 4 (uz)], [ВМҚ505 13-банд 3-қисм (uz)], [ПКМ505-2 п. 25 ч. 2 (uz)]")
    assert r.ok, r.errors
    assert not check_answer(con, "[ПКМ505 п. 999 ч. 1 (uz)]").ok
    assert "Н-1" in store.get_part(con, "NSCH", "13", 3, language="uz")[0]["text"]


def test_playbook_citations_exist(con):
    text = "".join((ROOT / "agents/legal/playbooks" / f).read_text(encoding="utf-8") for f in ("labor_dismissal.md", "business.md"))
    cites = re.findall(r"\[(?:ПКМ505|ПКМ177|ПКМ66|ПКМ704|ЗСОР|КоАП ст\. 49\^2)[^\]]*\]", text)
    assert len(cites) > 15
    r = check_answer(con, ", ".join(cites))
    assert r.ok, r.errors


@pytest.mark.parametrize("q,lang", [
    ("Упал на стройке, сломал руку, работал без оформления, кто заплатит за лечение?", "ru"),  # акт только на узбекском
    ("работодатель не даёт акт о несчастном случае на производстве", "ru"),
    ("Ishda yiqilib qo'limni sindirdim, ish beruvchi dalolatnoma tuzmayapti", "uz"),
])
def test_work_accident_search(con, q, lang):
    assert {"NSCH", "NSCH2"} & {h["code"] for h in search(con, q, language=lang, k=8)}


def test_road_accident_is_not_work_accident(con):
    assert not {"NSCH", "NSCH2"} & {h["code"] for h in search(con, "попал в ДТП, водитель сбил меня на переходе, сломал ногу", k=8)}


def test_employer_insurance_citations(con):
    r = check_answer(con, "[ЗСОР ст. 17 ч. 7], [ИБСҚ 17-модда 7-қисм (uz)], [ПКМ177 п. 3 ч. 1], [ВМҚ177 26-банд 1-қисм (uz)]")
    assert r.ok, r.errors
    assert "пятнадцати рабочих дней" in store.get_part(con, "SOTR", "17", 7, language="ru")[0]["text"]
    assert not check_answer(con, "[ПКМ177 п. 999 ч. 1]").ok


@pytest.mark.parametrize("q,lang", [
    ("Открыл фирму, обязан ли я страховать своих работников?", "ru"),
    ("страховая отказала в выплате работнику после травмы на производстве", "ru"),
    ("Firma ochdim, xodimlarimni sug'urta qilishim shartmi?", "uz"),
])
def test_employer_insurance_search(con, q, lang):
    assert {"SOTR", "SOTRP"} & {h["code"] for h in search(con, q, language=lang, k=8)}


def test_osago_is_not_employer_insurance(con):
    assert not {"SOTR", "SOTRP"} & {h["code"] for h in search(con, "езжу без страховки, какой штраф за ОСАГО", k=8)}


def test_business_registration_citations(con):
    r = check_answer(con, "[ПКМ66 п. 6^1 ч. 2], [ВМҚ66 20-банд 1-қисм (uz)], [ПКМ704 п. 38 ч. 1 (uz)]")
    assert r.ok, r.errors
    assert not check_answer(con, "[ПКМ66 п. 999 ч. 1]").ok


@pytest.mark.parametrize("q,lang,code", [
    ("как открыть ИП, нужна ли печать", "ru", "REGB"),
    ("отказали в регистрации ООО, что делать", "ru", "REGB"),
    ("минимальный уставный фонд для ООО", "ru", "REGB"),
    ("сменил адрес фирмы, за сколько дней сообщить", "ru", "REGB"),
    ("хочу закрыть фирму, сколько это займёт", "ru", "LIKV"),  # акт только на узбекском
    ("YaTT ochish uchun ro'yxatdan qanday o'taman?", "uz", "REGB"),
    ("Firmamni yopmoqchiman, qancha vaqt ketadi?", "uz", "LIKV"),
])
def test_business_registration_search(con, q, lang, code):
    assert code in [h["code"] for h in search(con, q, language=lang, k=8)]


@pytest.mark.parametrize("q", ["магазин закрылся и не вернул деньги за товар", "как зарегистрировать машину", "открыли уголовное дело"])
def test_not_business_registration(con, q):
    assert not {"REGB", "LIKV"} & {h["code"] for h in search(con, q, k=8)}


def test_registration_appendices(con):
    """Приложения к ПКМ № 66: только нужные таблицы, без бланков заявлений (23.12.2026)."""
    for lang, term, fund in (("ru", "30 минут", "400 млн"), ("uz", "30 минут", "400 млн")):
        arts = {r[0] for r in con.execute(
            "SELECT DISTINCT article FROM fragments WHERE code='REGB' AND language=? AND article LIKE 'прил%'", (lang,))}
        assert arts == {"прил2", "прил3", "прил7", "прил11"}
        assert term in store.get_part(con, "REGB", "прил3", 2, language=lang)[0]["text"]
        assert fund in store.get_part(con, "REGB", "прил11", 2, language=lang)[0]["text"]
    assert check_answer(con, "Срок до 30 минут [ПКМ66 прил. 3 ч. 2].").ok


def test_appendix_only_skips_forms():
    def blk(cls, n, text):
        return f'<div class="{cls} lx_elem"><div name="{n}" id="{n}">{text}</div></div>'
    row = "<table><tr><td>{}</td><td>x</td></tr></table>"
    banner = "APPL_BANNER_LANDSCAPE_TITLE"
    html = (blk(banner, 1, "ПРИЛОЖЕНИЕ № 1 к постановлению") + blk("ACT_TEXT", 2, "1. Пункт")
            + blk(banner, 3, "ПРИЛОЖЕНИЕ № 3 к Положению") + blk("ACT_FORM", 4, "СРОКИ")
            + blk("ACT_TITLE_APPL", 5, "установленные для регистрации") + blk("BY_DEFAULT", 6, row.format("срок"))
            + blk("FOOTNOTE", 7, "* сноска")
            + blk(banner, 8, "ПРИЛОЖЕНИЕ № 6а к Положению") + blk("BY_DEFAULT", 9, row.format("бланк"))
            + blk(banner, 10, "ПРИЛОЖЕНИЕ № 3 к постановлению") + blk("BY_DEFAULT", 11, row.format("чужое")))
    frags = parse_act(html, code="X", act_id="1", language="ru", source_url="", fetched_at="",
                      structure="std_points", appendix_table="rows", appendix_only=[3])
    assert [(f.article, f.part, f.text) for f in frags] == [
        ("1", 1, "1. Пункт"), ("прил3", 1, "срок | x"), ("прил3", 2, "* сноска")]
    assert frags[1].article_title == "Приложение. Сроки установленные для регистрации"


def test_nested_table_keeps_passport_numbering():
    inner = "<table><tr><td>до 14 мест</td><td>1 БРВ</td></tr></table>"
    html = ("<div name='7' id=\"7\"><table><tr><td>1.</td><td>Название:</td><td>лицензия</td></tr>"
            f"<tr><td>2.</td><td>Пошлина:</td><td>За машину: {inner}</td></tr>"
            "<tr><td>3.</td><td>Срок:</td><td>2 дня</td></tr></table></div>")
    items = _table_items(html, "7")
    assert [i.split(" | ")[0] for i in items[:3]] == ["1.", "2.", "3."]
    assert "до 14 мест" not in items[1]
    assert "до 14 мест | 1 БРВ" in items[3]


def _need_licenses(con):
    if not store.get_part(con, "LICP", "прил29", 1, language="uz"):
        pytest.skip("правила лицензирования не загружены")


def test_license_passports(con):
    _need_licenses(con)
    arts = [r[0] for r in con.execute(
        "SELECT DISTINCT article FROM fragments WHERE code='LICP' AND language='uz' AND article LIKE 'прил%'")]
    assert len(arts) >= 39
    for art in arts:
        if art == "прил1":  # схема процедуры, не паспорт
            continue
        for n in range(1, 13):
            assert store.get_part(con, "LICP", art, n, language="uz")[0]["text"].startswith(f"{n}."), (art, n)
    assert check_answer(con, "Молчание органа [ПКМ80 п. 20 ч. 1].").ok
    assert check_answer(con, "Аптека, 7 рабочих дней [ПКМ80 прил. 29 ч. 8 (uz)].").ok
    assert check_answer(con, "Карточка нужна [ПКМ636 п. 9 ч. 2 (uz)].").ok
    assert not check_answer(con, "Нет такого [ПКМ80 прил. 99 ч. 1 (uz)].").ok


@pytest.mark.parametrize("q,code,article", [
    ("Какая нужна лицензия, чтобы открыть аптеку?", "LICP", "прил29"),
    ("сколько стоит лицензия на медицинскую клинику", "LICP", "прил27"),
    ("лицензия на частный детский сад", "LICP", "прил2"),
    ("лицензия для турфирмы сколько стоит", "LICP", "прил5"),
    ("нужна ли таксисту лицензия", "LICT", "прил7"),
])
def test_license_search(con, q, code, article):
    _need_licenses(con)
    assert (code, article) in [(h["code"], h["article"]) for h in search(con, q, language="ru", k=8)]


@pytest.mark.parametrize("q,lang", [
    ("таксую без лицензии какой штраф", "ru"),
    ("поймали без лицензионной карточки, таксую", "ru"),
    ("Taksi qilish litsenziyasiz jarima", "uz"),
    ("Рухсатсиз такси қилиб ушланиб қолсам нима бўлади", "uz"),
])
def test_taxi_without_license_has_own_article(con, q, lang):
    assert ("KoAP", "176^3") in [(h["code"], h["article"]) for h in search(con, q, language=lang, k=8)]


def test_general_license_fine_warns_for_taxi(con):
    _need_licenses(con)
    general = "Нужна карточка [ПКМ636 п. 9 ч. 2 (uz)]. Штраф [КоАП ст. 165 ч. 8]."
    assert any("176^3" in w for w in check_answer(con, general).warnings)
    assert not any("общая норма" in w for w in check_answer(con, general + " [КоАП ст. 176^3 ч. 2]").warnings)
