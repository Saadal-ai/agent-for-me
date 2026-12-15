"""Раздел УК «Правовое значение терминов» (псевдостатья «терм», 15.12.2026)."""
from pathlib import Path

import pytest

from src.core.acquisition.lexuz_parse import parse_act
from src.core.knowledge import store
from src.core.verifier.citations import check_answer

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / store.DEFAULT_DB

HTML = (
    '<div class="CLAUSE_DEFAULT"><div name="1" id="1">Статья 302. Халатное отношение к службе</div></div>'
    '<div class="ACT_TEXT"><div name="2" id="2">Текст статьи.</div></div>'
    '<div class="TEXT_HEADER_DEFAULT"><div name="3" id="3">РАЗДЕЛ ВОСЬМОЙ ПРАВОВОЕ ЗНАЧЕНИЕ ТЕРМИНОВ</div></div>'
    '<div class="TABLE_STD lx_elem"><div class="lx_elem2"></div><div name="4" id="4" class="tabBox"><table><tr>'
    '<td><strong>Близкие родственники‎</strong></td><td><p>—‎</p></td><td>родители, дети.</td></tr></table></div></div>'
    '<div class="BY_DEFAULT"><div name="5" id="5">Значительный размер\n\n—‎\n\nот ста до трехсот.</div></div>'
)


def test_terms_section_is_separate_pseudo_article():
    frags = parse_act(HTML, code="UK", act_id="1", language="ru", source_url="u", fetched_at="t")
    assert [f.article for f in frags] == ["302", "терм", "терм"]
    assert frags[1].text == "Близкие родственники — родители, дети."
    assert frags[2].text == "Значительный размер — от ста до трехсот."


@pytest.mark.skipif(not DB.exists(), reason="локальной базы законов нет")
def test_terms_citation_checks():
    con = store.connect(DB)
    res = check_answer(con, "Брат это близкий родственник [УК терм. ч. 4] «кровные и сводные братья и сестры» [T1].")
    assert res.ok, res.errors
