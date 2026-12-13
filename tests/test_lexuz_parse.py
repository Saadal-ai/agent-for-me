from pathlib import Path

import pytest

from src.core.acquisition.lexuz_parse import LexuzParseError, parse_act

FIX = Path(__file__).parent / "fixtures" / "koap_ru_289_290.html"


def _parse(html, **kw):
    return parse_act(html, code="KoAP", act_id="97661", language="ru",
                     source_url="https://lex.uz/docs/97661", fetched_at="2026-12-13", **kw)


def test_parses_articles_and_parts():
    frags = _parse(FIX.read_text("utf-8"))
    arts = {f.article for f in frags}
    assert arts == {"289", "290"}
    p2 = [f for f in frags if f.article == "289" and f.part == 2][0]
    assert p2.text.startswith("Личный досмотр может производиться лицами одного пола")
    assert "двух понятых того же пола" in p2.text


def test_unofficial_translation_flag_goes_to_preceding_part():
    frags = {(f.article, f.part): f for f in _parse(FIX.read_text("utf-8"))}
    assert frags[("289", 3)].unofficial_translation is True
    assert frags[("289", 4)].unofficial_translation is False


def test_fails_loudly_on_garbage():
    with pytest.raises(LexuzParseError):
        _parse("<html><body><p>Страница не найдена</p></body></html>")


def test_fails_loudly_on_unknown_layout():
    junk = '<div class="NEW_LAYOUT x"><div name="1" id="1">текст</div></div>' * 5
    with pytest.raises(LexuzParseError):
        _parse(FIX.read_text("utf-8") + junk)
