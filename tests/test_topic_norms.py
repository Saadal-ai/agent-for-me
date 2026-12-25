"""Главные нормы бытовых тем: таблица, поиск, список для агента."""
import json
from pathlib import Path

import pytest

from src.core.knowledge import store, topic_norms
from src.core.retrieval.search import search

QUESTIONS = json.loads((Path(__file__).resolve().parents[1] / "eval/search_topics/questions.json").read_text("utf-8"))
FIRST = {"police_refuse": ("OVD", "16"), "police_silent": ("UPK", "329"), "forced_quit": ("TK", "160"),
         "withdraw": ("TK", "160"), "changed_terms": ("TK", "137"), "no_order": ("TK", "170"), "evict_adult": ("ZHK", "32")}


@pytest.fixture(scope="module")
def con():
    c = store.connect()
    if not {("OVD", "ru"), ("UPK", "ru"), ("TK", "ru"), ("ZHK", "ru"), ("OBR", "ru")} <= store.loaded_acts(c):
        pytest.skip("законы не загружены")
    return c


def test_table_points_to_real_norms(con):
    for t in topic_norms.load():
        assert 1 <= len(t.norms) <= 4
        for lang in ("ru", "uz"):
            for code, art, part in t.norms:
                assert store.get_part(con, code, art, part, language=lang), (t.what, code, art, part, lang)
        assert t.has in store.get_part(con, *t.norms[0], language="ru")[0]["text"], t.what


@pytest.mark.parametrize("q", [q for q in QUESTIONS if q["topic"] == "none"], ids=lambda q: q["question"][:30])
def test_similar_words_other_topic(q):
    assert topic_norms.for_question(q["question"]) == []


def test_everyday_questions_find_main_norm(con):
    for q in QUESTIONS:
        if q["topic"] != "none":
            found = {(r["code"], r["article"]) for r in search(con, q["question"], language=q["lang"], k=15)}
            want = FIRST[q["topic"]]
            assert want in found or (want == ("TK", "170") and ("TK", "174") in found), q["question"]


def test_shift_length_is_not_changed_terms():
    assert not topic_norms.for_question("Начальник каждый день оставляет нас после смены на два часа. Это законно?")


def test_listing_names_every_topic():
    text = topic_norms.listing()
    assert all(t.what in text for t in topic_norms.load())
