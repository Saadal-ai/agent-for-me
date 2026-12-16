import sqlite3
from pathlib import Path

import pytest

from src.core.acquisition.lexuz_parse import parse_act
from src.core.knowledge import store
from src.core.knowledge.normalize import normalize, detect_language
from src.core.retrieval.search import search
from src.core.verifier.citations import check_answer

FIX = Path(__file__).parent / "fixtures" / "koap_ru_289_290.html"


@pytest.fixture()
def con(tmp_path):
    c = store.connect(tmp_path / "t.sqlite")
    frags = parse_act(FIX.read_text("utf-8"), code="KoAP", act_id="97661", language="ru",
                      source_url="https://lex.uz/docs/97661", fetched_at="2026-12-13")
    store.replace_act(c, "KoAP", "ru", [f.to_dict() for f in frags], {"title": "КоАП"})
    return c


def test_true_quote_passes(con):
    r = check_answer(con, "[КоАП ст. 289 ч. 2] «в присутствии двух понятых того же пола»")
    assert r.ok, r.errors


def test_fake_quote_fails(con):
    r = check_answer(con, "[КоАП ст. 289 ч. 2] «досмотр можно проводить без понятых по усмотрению»")
    assert not r.ok


def test_missing_article_fails(con):
    r = check_answer(con, "Согласно [КоАП ст. 9999 ч. 1] всё можно.")
    assert not r.ok


def test_answer_without_citations_fails(con):
    assert not check_answer(con, "Всё будет хорошо.").ok


def test_quote_without_citation_fails(con):
    assert not check_answer(con, "Закон говорит «в присутствии двух понятых того же пола»").ok


def test_ellipsis_quote(con):
    r = check_answer(con, "[КоАП ст. 289 ч. 2] «Личный досмотр … двух понятых того же пола»")
    assert r.ok, r.errors


def test_reindex_is_idempotent(con):
    n1 = con.execute("select count(*) from fragments").fetchone()[0]
    frags = parse_act(FIX.read_text("utf-8"), code="KoAP", act_id="97661", language="ru",
                      source_url="x", fetched_at="2026-12-13")
    store.replace_act(con, "KoAP", "ru", [f.to_dict() for f in frags], {"title": "КоАП"})
    assert con.execute("select count(*) from fragments").fetchone()[0] == n1


def test_search_finds_personal_search(con):
    rows = search(con, "мент хочет обыскать без свидетелей", k=3)
    assert rows and rows[0]["article"] == "289"


def test_uz_normalization_cyr_lat_equal():
    assert normalize("Шахсни кўрикдан ўтказиш", "uz") == normalize("Shaxsni ko‘rikdan o'tkazish", "uz")


def test_detect_language():
    assert detect_language("Меня остановили") == "ru"
    assert detect_language("Мени тўхтатишди") == "uz"
    assert detect_language("I was stopped by police") == "en"


def test_cite_re_uk_upk_aliases():
    from src.core.verifier.citations import CITE_RE, CODE_ALIASES
    for text, code, art, part in [
        ("[УК ст. 168 ч. 1]", "UK", "168", "1"),
        ("[УПК ст. 226 ч. 3]", "UPK", "226", "3"),
        ("[ЖК 168-модда 1-қисм (uz)]", "UK", "168", "1"),
        ("[JPK 226-modda 3-qism (uz)]", "UPK", "226", "3"),
    ]:
        m = CITE_RE.search(text)
        assert m, text
        assert CODE_ALIASES[m.group("code").lower()] == code
        assert m.group("art") == art and (m.group("part") or m.group("part2")) == part


def test_detect_short_uz_latin_without_english_words():
    assert detect_language("Nikoh yoshi necha yosh?") == "uz"
