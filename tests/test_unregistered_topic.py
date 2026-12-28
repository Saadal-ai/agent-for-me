"""Тема «торгую или работаю на себя без ИП»: узнаётся по-русски и в обеих узбекских графиках."""
import json
from pathlib import Path

import pytest

from src.core.knowledge import store, topic_norms
from src.core.retrieval.search import search

SETS = Path(__file__).resolve().parents[1] / "eval/search_topics"
# наборы A и B участвовали в настройке; C закрытый, его результат записан в eval/business/REPORT.md
TUNED = [q for name in "AB" for q in json.loads((SETS / f"unregistered_set{name}.json").read_text("utf-8"))]


def topic():
    return next(t for t in topic_norms.load() if t.what.startswith("торгую или работаю на себя"))


@pytest.mark.parametrize("q", TUNED, ids=lambda q: q["id"])
def test_tuned_sets(q):
    assert topic().matches(q["question"]) is q["target"]


@pytest.mark.parametrize("text", ["рўйхатдан ўтмаганман", "ro'yxatdan o'tmaganman", "roʻyxatdan oʻtmaganman",
                                  "ro‘yxatdan o‘tmaganman", "royxatdan otmaganman"])
def test_fold_uz_joins_all_spellings(text):
    assert topic_norms.fold_uz(text) == "royxatdan otmaganman"


@pytest.mark.parametrize("q, lang", [
    ("Пеку торты дома на заказ, пришли из налоговой, грозят штрафом", "ru"),
    ("Uyda tort pishirib sotaman, soliqdan kelishdi, jarima qancha", "uz"),
    ("Уйда торт пишириб сотаман, солиқдан келишди, жарима қанча", "uz"),
])
def test_search_brings_main_norms(q, lang):
    con = store.connect()
    if not {("KoAP", lang), ("NK", lang)} <= store.loaded_acts(con):
        pytest.skip("акты не загружены")
    found = {(r["code"], r["article"]) for r in search(con, q, language=lang, k=9)}
    assert {("KoAP", "176"), ("NK", "219"), ("NK", "144")} <= found
