"""Просрочка и предельные проценты (25.12.2026): Положения ЦБ № 3030, 3618, 3205, закон о банковской тайне."""
import pytest

from src.core.knowledge import store, topic_norms
from src.core.retrieval.search import search
from src.core.verifier.citations import check_answer


@pytest.fixture(scope="module")
def con():
    c = store.connect()
    if not {("BPOT", "uz"), ("BNORM", "uz"), ("MPLAT", "uz"), ("BTAYNA", "ru")} <= store.loaded_acts(c):
        pytest.skip("акты о просрочке не загружены")
    return c


@pytest.mark.parametrize("cite, code", [
    ("[ЦБ3030 п. 37 ч. 2 (uz)]", "BPOT"), ("[МБ3030 37-банд 2-қисм (uz)]", "BPOT"),
    ("[ЦБ3618 п. 23 ч. 1 (uz)]", "BNORM"), ("[ЦБ3205 п. 11^1 ч. 1 (uz)]", "MPLAT"),
    ("[ЗБТ ст. 5 ч. 1]", "BTAYNA"), ("[БСТҚ 5-модда 1-қисм (uz)]", "BTAYNA"),
])
def test_citations(con, cite, code):
    r = check_answer(con, f"Есть правило {cite} [T1].")
    assert [c["code"] for c in r.citations] == [code]


@pytest.mark.parametrize("code, art, part, words", [
    ("MPLAT", "11", 1, "кунлик 0,3 фоиздан"), ("BNORM", "23", 1, "кунлик 0,25 фоиздан"),
    ("BPOT", "37", 2, "20:00 дан 8:00"), ("BPOT", "38", 1, "қарздорнинг розилиги"),
    ("BPOT", "44", 5, "ўн кундан кам"),
])
def test_numbers_used_in_playbook(con, code, art, part, words):
    assert words in store.get_part(con, code, art, part, language="uz")[0]["text"]


@pytest.mark.parametrize("q, language, want", [
    ("Банк звонит моим родным из-за просроченного кредита", "ru", {("BTAYNA", "5"), ("BPOT", "37")}),
    ("Банк продал мой долг коллекторам, это законно?", "ru", {("BPOT", "38")}),
    ("МФО берёт 1 процент в день, это законно?", "ru", {("MPLAT", "11"), ("MFO", "32")}),
    ("mikroqarz foizi kuniga eng ko'pi qancha", "uz", {("MPLAT", "11"), ("MPLAT", "11^1")}),
    ("что такое долговая нагрузка и какой предел", "ru", {("MPLAT", "10"), ("BNORM", "3")}),
])
def test_everyday_questions(con, q, language, want):
    assert want <= {(r["code"], r["article"]) for r in search(con, q, language=language, k=9)}


@pytest.mark.parametrize("q", ["позвонили из банка и попросили код из смс", "какой процент налога с продажи квартиры",
                               "банк не отдаёт вклад"])
def test_other_topics_stay_quiet(q):
    assert not [n for n in topic_norms.for_question(q) if n[0] in ("BPOT", "BNORM", "MPLAT", "BTAYNA")]
