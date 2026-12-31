"""Госпошлина (ЗРУ-600), штрафные баллы (ПКМ № 296, только uz), гарантии прав ребёнка (ЗРУ-139): 22.12.2026."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.core.acquisition.lexuz_parse import _html_table_rows  # noqa: E402


def test_html_table_rows_rowspan():
    page = ('<div class="TABLE_STD" id="77"><table><tr><td>Статья</td><td>Часть</td><td>Баллы</td></tr>'
            '<tr><td rowspan="2">128^3-модда</td><td>(биринчи қисм)</td><td>0,5</td></tr>'
            '<tr><td>(иккинчи қисм)</td><td>1</td></tr></table></div>')
    assert _html_table_rows(page, "77") == ["Статья | Часть | Баллы",
                                            "128^3-модда | (биринчи қисм) | 0,5",
                                            "128^3-модда | (иккинчи қисм) | 1"]
    assert _html_table_rows(page, "78") == []


def _con():
    from src.core.knowledge import store
    con = store.connect()
    if not (store.get_part(con, "GOSP", "19", language="ru") and store.get_part(con, "ZPRD", "14", language="ru")
            and store.get_part(con, "BALL", "прил2", language="uz")):
        pytest.skip("GOSP, BALL, ZPRD не загружены")
    return con


def test_gap_acts_citations():
    from src.core.verifier.citations import check_answer
    con = _con()
    r = check_answer(con, "[ЗГПР ст. 14 ч. 2] «Поездки за границу могут осуществляться только при согласии обоих родителей»\n"
                          "[ЗГП ст. 19 ч. 1], [ЗГП прил. 1 ч. 1], [ПКМ296 прил. 2 ч. 11 (uz)], [ВМҚ296 5-банд 1-қисм (uz)]")
    assert r.ok, r.errors
    assert [c["code"] for c in r.citations] == ["ZPRD", "GOSP", "GOSP", "BALL", "BALL"]


def test_penalty_points_table():
    from src.core.knowledge import store
    con = _con()
    rows = [p["text"] for p in store.get_part(con, "BALL", "прил2", language="uz")]
    red = [t for t in rows if t.startswith("128^4")]
    assert red and red[0].endswith("| 1")  # проезд на запрещающий сигнал: 1 балл


def test_credit_acts_citations():
    from src.core.knowledge import store
    from src.core.verifier.citations import check_answer
    con = store.connect()
    if not (store.get_part(con, "NPL", "218", language="ru") and store.get_part(con, "KRED", "16^1", language="ru")
            and store.get_part(con, "MFO", "33", language="ru")):
        pytest.skip("NPL, KRED, MFO не загружены")
    r = check_answer(con, "[ЗН ст. 218 ч. 1], [ЗОКИ ст. 16^1 ч. 1], [ЗНКО ст. 33 ч. 9], [ТҚТҚ 218-модда 1-қисм (uz)]")
    assert r.ok, r.errors
    assert [c["code"] for c in r.citations] == ["NPL", "KRED", "MFO", "NPL"]


def test_narrow_acts_do_not_crowd_civil_code():
    from src.core.knowledge import store
    from src.core.retrieval.search import search
    con = store.connect()
    if not store.get_part(con, "NPL", "218", language="ru"):
        pytest.skip("NPL не загружен")
    codes = [r["code"] for r in search(con, "Через сколько лет нельзя будет взыскать долг через суд?", k=15)]
    assert "NPL" not in codes[:5]
    assert "KRED" in [r["code"] for r in search(con, "как поставить запрет на получение кредитов на моё имя", k=3)]


def test_bank_law_embedded_edition():
    from src.core.knowledge import store
    from src.core.verifier.citations import check_answer
    con = store.connect()
    if not store.get_part(con, "BANK", "66", language="ru"):
        pytest.skip("BANK не загружен")
    # статья 1 новой редакции, а не «Статья 1. Внести в Закон…» закона-обёртки ЗРУ-580
    assert store.get_part(con, "BANK", "1", 1, language="ru")[0]["text"].startswith("Целью настоящего Закона")
    r = check_answer(con, "[ЗОБ ст. 66 ч. 1], [ББФТҚ 66-модда 1-қисм (uz)]")
    assert r.ok, r.errors


def test_range_citation_is_rejected_not_silently_skipped():
    from src.core.verifier.citations import check_answer
    con = _con()
    for bad in ("[КоАП ст. 128 ч. 1–2]", "[КоАП ст. 128 ч. 1, ч. 2]"):
        res = check_answer(con, f"Норма {bad}.")
        assert not res.ok and any("не распознана" in e for e in res.errors), bad
    assert check_answer(con, "Норма [КоАП ст. 128 ч. 1]–[КоАП ст. 128 ч. 2].").ok


def test_housing_land_enforcement_acts_cited():
    from src.core.knowledge import store
    from src.core.verifier.citations import check_answer
    con = store.connect()
    if not (store.get_part(con, "ZHK", "1", language="ru") and store.get_part(con, "ZEMK", "30", language="ru")
            and store.get_part(con, "ISP", "52", language="ru")):
        pytest.skip("ZHK, ZEMK, ISP не загружены")
    assert store.get_part(con, "ISP", "52", 1, language="ru")[0]["text"].startswith("Взыскание по исполнительным документам")
    r = check_answer(con, "[ЖилК ст. 1 ч. 1], [ЗемК ст. 30 ч. 1], [ЗИСА ст. 52 ч. 1], [УЖК 1-modda 1-qism (uz)], "
                          "[ЕрК 30-modda 1-qism (uz)], [СҲИТҚ 52-modda 1-qism (uz)]")
    assert r.ok, r.errors


def test_mkd_and_registration_acts():
    from src.core.knowledge import store
    from src.core.retrieval.search import search
    from src.core.verifier.citations import check_answer
    con = store.connect()
    if not (store.get_part(con, "MKD", "1", language="ru") and store.get_part(con, "PROP", "1", language="uz")):
        pytest.skip("MKD, PROP не загружены")
    r = check_answer(con, "[ЗУМД ст. 1 ч. 1], [КУБТҚ 1-modda 1-qism (uz)], [ВМҚ224 1-банд 1-қисм (uz)]")
    assert r.ok, r.errors
    hits = search(con, "sobiq erimni kvartiradan ro'yxatdan chiqarish", language="uz", k=15)
    assert any(h["code"] == "PROP" for h in hits)


def test_mkd_rules_uz_only_and_repealed_guard():
    from src.core.knowledge import store
    from src.core.verifier.citations import check_answer
    import importlib.util
    con = store.connect()
    if not store.get_part(con, "MKDR", "1", language="uz"):
        pytest.skip("MKDR не загружен")
    assert check_answer(con, "[МКДҚ 1-банд 1-қисм (uz)]").ok
    spec = importlib.util.spec_from_file_location("load_lexuz", Path(__file__).resolve().parents[1] / "scripts/load_lexuz.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.REPEALED_RE.search("<div>Акт утратил силу&nbsp;06.05.2026</div>")
    assert mod.REPEALED_RE.search("Ҳужжат кучини йўқотган&nbsp;06.05.2026")


def test_basement_and_building_norms():
    from src.core.knowledge import store
    from src.core.retrieval.search import search
    from src.core.verifier.citations import check_answer
    con = store.connect()
    if not (store.get_part(con, "SHNK", "47", language="uz") and store.get_part(con, "PODV", "1", language="uz")):
        pytest.skip("SHNK, PODV не загружены")
    assert "ҳожатхоналар" in store.get_part(con, "SHNK", "47", 2, language="uz")[0]["text"]
    assert check_answer(con, "[ШНҚ 47-банд 2-қисм (uz)], [ВМҚ648 1-банд 1-қисм (uz)]").ok
    hits = search(con, "qo'shni oshxona ustiga hammom qilmoqchi", language="uz", k=15)
    assert any(h["code"] == "SHNK" for h in hits)


def test_security_fire_acts_and_refinancing_fact():
    from src.core.knowledge import store
    from src.core.tools import practical
    from src.core.verifier.citations import check_answer
    assert any(f["key"] == "cbu_refinancing_rate" and f["verified"] for f in practical.find("ставка рефинансирования"))
    con = store.connect()
    if not (store.get_part(con, "OHR", "1", language="ru") and store.get_part(con, "POZH", "1", language="ru")):
        pytest.skip("OHR, POZH не загружены")
    r = check_answer(con, "[ЗОД ст. 1 ч. 1], [ҚФТҚ 1-modda 1-qism (uz)], [ЗПБ ст. 1 ч. 1], [ЁХТҚ 1-modda 1-qism (uz)]")
    assert r.ok, r.errors


def test_opek_guardianship_law():
    from src.core.verifier.citations import check_answer
    from src.core.knowledge import store
    from src.core.retrieval.search import search
    con = store.connect()
    if not store.get_part(con, "OPEK", "20", language="ru"):
        pytest.skip("OPEK не загружен")
    r = check_answer(con, "[ЗОиП ст. 20 ч. 1], [ВҲТҚ 19-modda 1-qism (uz)], [ЗОиП ст. 21 ч. 5]")
    assert r.ok, r.errors
    assert "OPEK" in [h["code"] for h in search(con, "родители уехали на заработки опекун для ребенка", k=15)]


def test_gradk_zalr_prof():
    from src.core.knowledge import store
    from src.core.retrieval.search import search
    from src.core.verifier.citations import check_answer
    con = store.connect()
    if not (store.get_part(con, "GRADK", "27", language="ru") and store.get_part(con, "ZALR", "13", language="ru")
            and store.get_part(con, "PROF", "9", language="ru")):
        pytest.skip("GRADK, ZALR, PROF не загружены")
    r = check_answer(con, "[ГрадК ст. 27 ч. 1], [ЗЗР ст. 13 ч. 1], [ЗПБП ст. 9 ч. 1], [ГРТҚ 13-modda 1-qism (uz)]")
    assert r.ok, r.errors
    assert "ZALR" in [h["code"] for h in search(con, "как проверить машину на залог перед покупкой", k=15)]


def test_profl_pdn():
    from src.core.knowledge import store
    from src.core.retrieval.search import search
    from src.core.verifier.citations import check_answer
    con = store.connect()
    if not (store.get_part(con, "PROFL", "38", language="ru") and store.get_part(con, "PDN", "21", language="ru")):
        pytest.skip("PROFL, PDN не загружены")
    r = check_answer(con, "[ЗОПП ст. 38 ч. 1], [ЗПД ст. 21 ч. 1], [ҲПТҚ 39-modda 1-qism (uz)]")
    assert r.ok, r.errors
    assert "PROFL" in [h["code"] for h in search(con, "как снять сына с профилактического учёта в милиции", k=15)]


def test_obrz_komu():
    from src.core.knowledge import store
    from src.core.verifier.citations import check_answer
    con = store.connect()
    if not (store.get_part(con, "OBRZ", "1", language="ru") and store.get_part(con, "KOMU2", "1", language="ru")):
        pytest.skip("OBRZ, KOMU не загружены")
    r = check_answer(con, "[ЗОбр ст. 1 ч. 1], [ПКУ1 п. 1 ч. 1], [ПКУ2 п. 1 ч. 1], [ТТҚ 1-modda 1-qism (uz)]")
    assert r.ok, r.errors



def test_voin():
    from src.core.knowledge import store
    from src.core.retrieval.search import search
    from src.core.verifier.citations import check_answer
    con = store.connect()
    if not store.get_part(con, "VOIN", "21", language="ru"):
        pytest.skip("VOIN не загружен")
    r = check_answer(con, "[ЗВО ст. 21 ч. 10], [ЗВО ст. 21 ч. 11], [ҲМТҚ 21-modda 1-qism (uz)]")
    assert r.ok, r.errors
    assert "VOIN" in [h["code"] for h in search(con, "сына-студента очника забирают в армию, положена ли отсрочка", k=15)]


def test_backlog_a_acts():
    from src.core.knowledge import store
    from src.core.retrieval.search import search
    from src.core.verifier.citations import check_answer
    con = store.connect()
    if not store.get_part(con, "PENS", "1", language="ru") or not store.get_part(con, "AVTO", "61", language="ru"):
        pytest.skip("акты порции А не загружены")
    r = check_answer(con, "[ЗГПО ст. 37 ч. 4], [ЗОН ст. 47 ч. 1], [ПРТС п. 61 ч. 1], [ППВС п. 31 ч. 4]")
    assert r.ok, r.errors
    codes = [h["code"] for h in search(con, "пенсионер не начисляют пенсию за годы работы стаж", k=15)]
    assert "PENS" in codes
    assert "AVTO" in [h["code"] for h in search(con, "продал машину, как снять её с учёта", k=15)]


def test_backlog_b_acts():
    from src.core.knowledge import store
    from src.core.retrieval.search import search
    from src.core.verifier.citations import check_answer
    con = store.connect()
    if not store.get_part(con, "PERV", "98", language="ru") or not store.get_part(con, "PKRED", "1", language="ru"):
        pytest.skip("акты порции Б не загружены")
    r = check_answer(con, "[ЗПК ст. 1 ч. 1], [ППП п. 98 ч. 1], [УП5156 п. 1 ч. 1]")
    assert r.ok, r.errors
    assert "PERV" in [h["code"] for h in search(con, "таксист высадил меня на полпути и не вернул деньги", k=15)]


def test_backlog_found_acts():
    from src.core.knowledge import store
    from src.core.retrieval.search import search
    from src.core.verifier.citations import check_answer
    con = store.connect()
    if not store.get_part(con, "PENSP", "76", language="ru") or not store.get_part(con, "SHKOLA", "42", language="ru"):
        pytest.skip("PENSP/SHKOLA не загружены")
    r = check_answer(con, "[ПНП п. 76 ч. 1], [ПОСО п. 42 ч. 1]")
    assert r.ok, r.errors
    assert "PENSP" in [h["code"] for h in search(con, "нет трудовой книжки, как подтвердить стаж для пенсии", k=15)]


def test_dols_and_police_call():
    from src.core.knowledge import store
    from src.core.retrieval.search import search
    from src.core.verifier.citations import check_answer
    con = store.connect()
    if not store.get_part(con, "DOLS", "41", language="ru"):
        pytest.skip("DOLS не загружен")
    r = check_answer(con, "[ПДС п. 41 ч. 3], [ОВД ст. 17 ч. 9]")
    assert r.ok, r
    assert "DOLS" in [h["code"] for h in search(con, "застройщик задерживает сдачу квартиры в новостройке на год", k=15)]
    codes = [(h["code"], h["article"]) for h in search(con, "меня вызвали в полицию на беседу без повестки, обязан ли идти", k=15)]
    assert ("OVD", "17") in codes


def test_fr19_gap_acts():
    from src.core.knowledge import store
    from src.core.retrieval.search import search
    from src.core.verifier.citations import check_answer
    con = store.connect()
    if not store.get_part(con, "POGRZ", "5", language="ru") or not store.get_part(con, "VUZ", "43", language="ru"):
        pytest.skip("акты fr19 не загружены")
    r = check_answer(con, "[ЗТур ст. 1 ч. 1], [ЗДК ст. 1 ч. 1], [ЗПХД ст. 1 ч. 1], [ПМП п. 35 ч. 1], "
                          "[ППЗ п. 25 ч. 1], [ПОВУЗ п. 43 ч. 1], [ЗОКН ст. 1 ч. 1], [ЗОАН ст. 1 ч. 1]")
    assert r.ok, r.errors
    assert "TURIZM" in [h["code"] for h in search(con, "турагентство отменило тур, а деньги не возвращает", k=15)]
    assert "VUZ" in [h["code"] for h in search(con, "меня отчислили из университета, можно восстановиться", k=15)]
    assert "POGRZ" in [h["code"] for h in search(con, "брат умер в России, как перевезти тело домой", k=15)]
    assert "ARXEO" not in [h["code"] for h in search(con, "на складе испортили мой товар", k=15)]


def test_fr20_customs_copyright():
    from src.core.knowledge import store
    from src.core.retrieval.search import search
    from src.core.verifier.citations import check_answer
    con = store.connect()
    if not store.get_part(con, "TAMK", "157", language="ru") or not store.get_part(con, "KM244", "1", language="uz"):
        pytest.skip("TAMK/KM244 не загружены")
    r = check_answer(con, "[ТамК ст. 157 ч. 2], [ЗААП ст. 1 ч. 1], [ПКМ244 п. 1 ч. 6], [ПКМ700 п. 1 ч. 1]")
    assert r.ok, r.errors
    assert "TAMK" in [h["code"] for h in search(con, "посылку из Китая задержали на таможне, какой лимит без пошлины", k=15)]
    assert "AVTP" in [h["code"] for h in search(con, "в кафе включаю музыку, требуют платить за авторские права", k=15)]


def test_fr21_employment_agency():
    from src.core.knowledge import store
    from src.core.retrieval.search import search
    from src.core.verifier.citations import check_answer
    con = store.connect()
    if not store.get_part(con, "CHAZ", "13", language="ru"):
        pytest.skip("CHAZ не загружен")
    assert check_answer(con, "[ЗЧАЗ ст. 13 ч. 10]").ok
    assert ("CHAZ", "13") in [(h["code"], h["article"]) for h in search(con, "фирма обещала работу в Корее, взяла деньги и пропала", k=15)]
    assert "CHAZ" not in [h["code"] for h in search(con, "муж уехал в Россию на заработки, как подать на алименты", k=15)]


def test_fr22_gap_acts():
    from src.core.knowledge import store
    from src.core.retrieval.search import search
    from src.core.verifier.citations import check_answer
    con = store.connect()
    if not store.get_part(con, "MSEK", "60", language="ru") or not store.get_part(con, "RYBA", "19", language="uz"):
        pytest.skip("акты fr22 не загружены")
    r = check_answer(con, "[ЗТЗ ст. 26 ч. 1], [ЗПЛИ ст. 1 ч. 1], [ПМСЭК п. 60 ч. 1], [ПЛР п. 19 ч. 1]")
    assert r.ok, r.errors
    assert ("MSEK", "60") in [(h["code"], h["article"]) for h in search(con, "отцу сняли инвалидность на переосвидетельствовании, как обжаловать", k=20)]
    assert ("KoAP", "90") in [(h["code"], h["article"]) for h in search(con, "ловил рыбу удочкой в нерест, инспектор забрал удочку", k=20)]
    assert "TZNAK" in [h["code"] for h in search(con, "другая фирма зарегистрировала моё название как товарный знак", k=20)]


def test_fr23_gap_acts():
    from src.core.knowledge import store
    from src.core.retrieval.search import search
    from src.core.verifier.citations import check_answer
    con = store.connect()
    if not store.get_part(con, "VUDS", "76", language="ru") or not store.get_part(con, "VODK", "1", language="ru"):
        pytest.skip("акты fr23 не загружены")
    r = check_answer(con, "[ЗЛС ст. 20 ч. 1], [ПРЛС п. 27 ч. 1], [ВодК ст. 1 ч. 1], [ПВУ п. 76 ч. 1]")
    assert r.ok, r.errors
    assert "VUDS" in [h["code"] for h in search(con, "переехал из России, можно ли ездить по российским правам, как обменять", k=20)]
    assert "VODK" in [h["code"] for h in search(con, "сосед перекрыл арык, вода не доходит до моего огорода", k=20)]
    assert {"LEK", "APTK"} & {h["code"] for h in search(con, "в аптеке без спроса заменили лекарство по рецепту на дешёвый аналог", k=20)}


def test_fr24_social_insurance_and_fees():
    from src.core.knowledge import store
    from src.core.retrieval.search import search
    from src.core.verifier.citations import check_answer
    con = store.connect()
    if not store.get_part(con, "SSPOL", "24", language="uz") or not store.get_part(con, "GSS", "3", language="ru"):
        pytest.skip("акты соцстрахования не загружены")
    r = check_answer(con, "[ЗГСС ст. 3 ч. 6], [УП206 п. 2 ч. 9], [ПГСС п. 24 ч. 1 (uz)]")
    assert r.ok, r.errors
    codes = {h["code"] for h in search(con, "беременна, директор говорит декретные не платим, это дело государства", k=20)}
    assert {"SSUP", "SSPOL", "GSS"} & codes
    # ставки госпошлины теперь по строкам таблицы: развод в ЗАГСе находится отдельной частью
    hits = search(con, "сколько госпошлина за регистрацию развода в ЗАГСе по взаимному согласию", k=20)
    assert any(h["code"] == "GOSP" and h["article"] == "прил1" for h in hits)


def test_fr25_citizenship():
    from src.core.knowledge import store
    from src.core.retrieval.search import search
    from src.core.verifier.citations import check_answer
    con = store.connect()
    if not store.get_part(con, "GRAZ", "14", language="ru"):
        pytest.skip("GRAZ не загружен")
    assert check_answer(con, "[ЗГР ст. 14 ч. 1]").ok
    hits = search(con, "дочь родилась в Москве, есть только российское свидетельство, как оформить гражданство Узбекистана", k=20)
    assert ("GRAZ", "14") in [(h["code"], h["article"]) for h in hits]
    assert "GRAZ" not in [h["code"] for h in search(con, "иностранец без гражданства работает без разрешения, какой штраф", k=20)][:3]
