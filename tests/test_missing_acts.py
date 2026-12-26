"""Воздушный кодекс, правила перевозки, платежи, здоровье, интернет-торговля, свет, газ, собаки (26.12.2026)."""
import importlib.util
from pathlib import Path

import pytest

from src.core.knowledge import store
from src.core.retrieval.search import search
from src.core.verifier.citations import check_answer

CODES = {("VOZD", "ru"), ("AVIAP", "uz"), ("PLAT", "ru"), ("ZDOR", "ru"), ("ECOM", "ru"), ("ELEK", "ru"), ("GAZP", "ru"), ("PES", "ru")}


@pytest.fixture(scope="module")
def con():
    c = store.connect()
    if not CODES <= store.loaded_acts(c):
        pytest.skip("новые акты не загружены")
    return c


@pytest.mark.parametrize("cite, code", [
    ("[ВозК ст. 124 ч. 1]", "VOZD"), ("[ҲавоК 124-модда 1-қисм (uz)]", "VOZD"), ("[ПВП п. 130^2 ч. 1 (uz)]", "AVIAP"),
    ("[ЗПлат ст. 37 ч. 4]", "PLAT"), ("[ТТТҚ 37-модда 4-қисм (uz)]", "PLAT"), ("[ЗОЗ ст. 25 ч. 4]", "ZDOR"),
    ("[ЗЭК ст. 26 ч. 3]", "ECOM"), ("[ППЭ п. 136 ч. 1]", "ELEK"), ("[ППГ п. 86 ч. 1]", "GAZP"),
    ("[ТГФҚ 86-банд 1-қисм (uz)]", "GAZP"), ("[ПСС п. 12 ч. 4]", "PES"),
])
def test_citations(con, cite, code):
    r = check_answer(con, f"Есть правило {cite} [T1].")
    assert [c["code"] for c in r.citations] == [code]
    assert not r.errors


@pytest.mark.parametrize("code, art, part, language, words", [
    ("VOZD", "124", 1, "ru", "в течение шести месяцев"), ("AVIAP", "130^2", 1, "uz", "зарарни қоплаши шарт"),
    ("PLAT", "37", 3, "ru", "немедленно блокирует"), ("PLAT", "36", 7, "ru", "пятнадцати дней"),
    ("ZDOR", "25", 4, "ru", "выписки из медицинских документов"), ("ECOM", "26", 3, "ru", "возврата денежной суммы"),
    ("GAZP", "9", 8, "ru", "нарушения целостности установленных пломб"), ("GAZP", "86", 1, "ru", "возлагается на потребителя"),
    ("ELEK", "137", 2, "ru", "в двух экземплярах"), ("PES", "19", 10, "ru", "на 10 дней"),
])
def test_norms_used_in_playbooks(con, code, art, part, language, words):
    assert words in store.get_part(con, code, art, part, language=language)[0]["text"]


@pytest.mark.parametrize("q, language, want", [
    ("рейс задержали на 13 часов, что положено", "ru", {("AVIAP", "130^2"), ("VOZD", "124")}),
    ("газовики составили акт что сорвана пломба на счётчике, грозят отключить газ", "ru", {("GAZP", "9"), ("GAZP", "86")}),
    ("пришли из электросетей, говорят счётчик взломан, забирают его", "ru", {("ELEK", "137")}),
    ("мошенники списали деньги с карты по коду из смс", "ru", {("PLAT", "37")}),
    ("соседская собака без намордника укусила ребёнка", "ru", {("PES", "12")}),
])
def test_everyday_questions(con, q, language, want):
    assert want <= {(r["code"], r["article"]) for r in search(con, q, language=language, k=9)}


def test_appendix_number_differs_by_language():
    spec = importlib.util.spec_from_file_location("load_lexuz", Path(__file__).parents[1] / "scripts/load_lexuz.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    assert m._appendix({"appendix": {"ru": 2, "uz": 3}}, "uz") == 3
    assert m._appendix({"appendix": 1}, "ru") == 1
    assert m._appendix({}, "ru") == m._appendix({}, "uz")


@pytest.mark.parametrize("q, bad", [
    ("Пришёл долг за газ 4 миллиона, начислили по норме, грозят отключить, а у нас двое детей", "микрозайм"),
    ("Пришёл долг за газ 4 миллиона, начислили по норме, я плачу каждый месяц, у нас дети", "алименты"),
    ("Qo'shnining iti onamga tashlandi, tishlamadi, telefoni sindi, pulini to'lamayapti", "зубы"),
])
def test_topics_do_not_mix(q, bad):
    from src.core.knowledge import topic_norms
    assert not [t.what for t in topic_norms.load() if t.matches(q) and bad in t.what]
