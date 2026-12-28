"""Все 41 тема подсказок на двух независимых наборах вопросов (26.12.2026).

Набор A служил для настройки, набор B измерен один раз после неё: пороги B только ловят ухудшение.
"""
import json
from pathlib import Path

import pytest

from src.core.knowledge import topic_norms

SETS = Path(__file__).resolve().parents[1] / "eval/search_topics"


@pytest.mark.parametrize("name,min_found,max_traps", [("A", 160, 0), ("B", 90, 5)])
def test_topics_found_and_traps_silent(name, min_found, max_traps):
    topics = topic_norms.load()
    assert len(topics) >= 41
    found = traps = 0
    for item in json.loads((SETS / f"topics41_set{name}.json").read_text("utf-8")):
        hits = {i for i, t in enumerate(topics, 1) if t.matches(item["question"])}
        if item["topics"]:
            found += bool(hits & set(item["topics"]))
        else:
            traps += bool(hits)
    assert found >= min_found
    assert traps <= max_traps


def test_menu_shows_guess_and_list():
    known = "Соседи сверху затопили квартиру, кто заплатит за ремонт?"
    assert "Тема угадана по словам: 12 «" in topic_norms.menu(known)
    assert topic_norms.menu("пересмотр решения суда") == ""  # короткий запрос словами закона
    menu = topic_norms.menu("Скажите пожалуйста какие документы нужны чтобы усыновить ребёнка?")
    assert f"{len(topic_norms.load())}. " in menu and "topics НОМЕР" in menu


def test_topics_command_prints_norms_by_number(capsys):
    from src import cli
    from src.core.knowledge import store
    con = store.connect()
    if not con.execute("SELECT 1 FROM fragments WHERE code='TK' LIMIT 1").fetchone():
        pytest.skip("база законов не загружена")
    assert cli.main(["topics", "3"]) == 0
    assert "[TK ст. 160 ч. 13]" in capsys.readouterr().out
    assert cli.main(["topics", "0"]) == 1
