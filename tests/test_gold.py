"""Эталоны agents/legal/gold/gold.jsonl: формат и наличие каждой ожидаемой ссылки в базе.

Проверка ссылок пропускается, если локальной базы нет (она не хранится в git:
сначала python -X utf8 scripts/load_lexuz.py).
"""
import json
from collections import Counter
from pathlib import Path

import pytest

from src.core.knowledge import store

ROOT = Path(__file__).resolve().parents[1]
GOLD = ROOT / "agents/legal/gold/gold.jsonl"
DB = ROOT / store.DEFAULT_DB
REQUIRED = {"id", "lang", "question", "origin", "expected_citations", "must_say", "must_flag_unknown",
            "risk", "split", "verified"}


def _records():
    return [json.loads(line) for line in GOLD.read_text("utf-8").splitlines() if line.strip()]


def _parse_cite(c: str):
    code, rest = c.split(" ", 1)
    art, part = rest.split(":")
    return code, art, int(part)


def test_gold_format():
    recs = _records()
    assert len(recs) >= 30
    assert len({r["id"] for r in recs}) == len(recs), "повторяющиеся id"
    for r in recs:
        assert REQUIRED <= r.keys(), r["id"]
        assert r["lang"] in {"ru", "uz", "en"}
        assert r["split"] in {"train", "dev", "test"}
        assert r["verified"] is False, "без юриста verified=true не ставим"
        assert r["origin"] in {"owner_question", "article", "pdd", "ovd", "upk", "uk", "tk", "nk", "posob", "civil", "traffic", "business"}
        assert r["expected_citations"], r["id"]
        for c in r["expected_citations"]:
            _parse_cite(c)
    langs = Counter(r["lang"] for r in recs)
    assert langs["uz"] >= len(recs) // 4
    splits = Counter(r["split"] for r in recs)
    assert splits["dev"] >= 3 and splits["test"] >= 3


@pytest.mark.skipif(not DB.exists(), reason="локальной базы законов нет")
def test_every_expected_citation_exists_in_base():
    from src.core.verifier.citations import UZ_ONLY_CODES
    con = store.connect(DB)
    missing = []
    for r in _records():
        for c in r["expected_citations"]:
            code, art, part = _parse_cite(c)
            lang = "uz" if code in UZ_ONLY_CODES else r["lang"]  # акты только на узбекском (НСБУ, перечень самозанятых)
            if not store.get_part(con, code, art, part, language=lang):
                missing.append(f"{r['id']}: {c} ({r['lang']})")
    assert not missing, "нет в базе: " + "; ".join(missing)
