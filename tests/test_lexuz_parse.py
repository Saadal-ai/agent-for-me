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


def _blk(cls, eid, text):
    return (f'<div class="{cls} lx_elem"><div class="lx_elem2"><span>кнопки</span></div>'
            f'<div name="{eid}" id="{eid}">{text}</div></div>')


def test_uz_heading_with_space_before_hyphen():
    # так на lex.uz записан заголовок ст. 184^3 узбекского КоАП: «184<sup>3</sup> -модда.»
    html = (_blk("CLAUSE_DEFAULT", 1, "184<sup>2</sup>-модда. Биринчи") + _blk("ACT_TEXT", 2, "Матн А")
            + _blk("CLAUSE_DEFAULT", 3, "184<sup>3</sup> -модда. Иккинчи") + _blk("ACT_TEXT", 4, "Матн Б"))
    frags = parse_act(html, code="KoAP", act_id="97664", language="uz", source_url="u", fetched_at="d")
    assert [(f.article, f.text) for f in frags] == [("184^2", "Матн А"), ("184^3", "Матн Б")]


def test_unrecognized_article_heading_fails_loudly():
    html = (_blk("CLAUSE_DEFAULT", 1, "Статья 10. Первая") + _blk("ACT_TEXT", 2, "Текст")
            + _blk("CLAUSE_DEFAULT", 3, "Статья 11 Вторая без точки") + _blk("ACT_TEXT", 4, "Текст"))
    with pytest.raises(LexuzParseError):
        _parse(html)
