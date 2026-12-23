"""ПКМ № 318 от 15.05.2025 (только uz): полоса для автобусов с 23:00 до 06:00 (23.12.2026)."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.core.acquisition.lexuz_parse import parse_std_points  # noqa: E402

PAGE = ('<div class="ACT_TITLE"><div name="1" id="e1">Транспорт воситаларидан фойдаланиш тўғрисида</div></div>'
        '<div class="ACT_TEXT"><div name="2" id="e2">Преамбула.</div></div>'
        '<div class="ACT_TEXT"><div name="3" id="e3">1. Биринчи банд.</div></div>'
        '<div class="ACT_TEXT"><div name="4" id="e4">2. Таклифлари маъқуллансин:</div></div>'
        '<div class="ACT_TEXT"><div name="5" id="e5">соат 23.00 дан 06.00 га қадар ҳаракатланишига;</div></div>'
        '<div class="SIGNATURE"><div name="6" id="e6">Бош вазир</div></div>'
        '<div class="ACT_ESSENTIAL_ELEMENTS"><div name="7" id="e7">Тошкент ш.,</div></div>'
        '<div class="APPL_BANNER_LANDSCAPE_TITLE"><div name="8" id="e8">қарорига ИЛОВА</div></div>'
        '<div class="ACT_TEXT"><div name="9" id="e9">1. Илова банди.</div></div>')


def test_decree_body_points():
    frags = parse_std_points(PAGE, code="KM318", act_id="x", language="uz", source_url="u", fetched_at="t", appendix=0)
    assert [(f.article, f.part) for f in frags] == [("1", 1), ("2", 1), ("2", 2)]
    assert frags[0].article_title.startswith("Транспорт воситаларидан")


def test_km318_citation_and_pending():
    from src.core.knowledge import store
    from src.core.pending import pending_for
    from src.core.verifier.citations import check_answer
    con = store.connect()
    if not store.get_part(con, "KM318", "2", language="uz"):
        pytest.skip("KM318 не загружен")
    r = check_answer(con, "[ПКМ318 п. 2 ч. 2 (uz)] «соат 23.00 дан 06.00 га қадар йўналишли транспорт воситалари»")
    assert r.ok, r.errors
    assert [c["code"] for c in r.citations] == ["KM318"]
    assert pending_for("PDD", "132") and pending_for("KoAP", "128^7")
