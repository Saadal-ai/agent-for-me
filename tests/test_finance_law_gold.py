"""Эталоны финансового агента по Закону «О бухгалтерском учете»: нормы есть в базе, must_say есть в тексте."""
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
GOLD = ROOT / "agents/finance/gold/law_gold.jsonl"


def test_law_gold_norms_exist():
    from src.core.conductor import route
    from src.core.knowledge import store
    con = store.connect()
    if not store.get_part(con, "BUX", "29", language="ru"):
        pytest.skip("Закон о бухучёте не загружен")
    recs = [json.loads(x) for x in GOLD.read_text("utf-8").splitlines() if x.strip()]
    assert {r["split"] for r in recs} == {"train", "dev", "test"}
    for r in recs:
        lang = "uz" if r["lang"] == "uz" else "ru"
        text = ""
        for c in r["expected_citations"]:
            code, rest = c.split(" ", 1)
            art, part = rest.split(":")
            rows = store.get_part(con, code, art, language=lang) or store.get_part(con, code, art, language="uz")
            assert len(rows) >= int(part), c
            text += rows[int(part) - 1]["text"]
        for m in r["must_say"]:
            assert m.lower() in text.lower(), (r["id"], m)
        rt = route(con, r["question"])
        assert (rt.agent, rt.domain) == ("finance", "accounting"), r["id"]


def test_nsbu21_loaded_as_account_groups():
    from src.core.knowledge import store
    con = store.connect()
    rows = store.get_part(con, "NSBU21", "6000", language="uz")
    if not rows:
        pytest.skip("НСБУ 21 не загружен")
    assert rows[0]["article_title"].startswith("Мол етказиб берувчилар")
    assert any("6010" in r["text"] for r in rows)
    n = con.execute("SELECT count(DISTINCT article) FROM fragments WHERE code='NSBU21'").fetchone()[0]
    assert n >= 80
