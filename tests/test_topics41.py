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
