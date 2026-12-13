"""Парсер постановлений по пунктам (ПДД). Фикстура: настоящие блоки страницы lex.uz/docs/5953887."""
from pathlib import Path

import pytest

from src.core.acquisition.lexuz_parse import LexuzParseError, parse_act

FIX = Path(__file__).parent / "fixtures" / "pdd_ru_points.html"


def _parse(page, **kw):
    kw.setdefault("min_articles", 1)
    return parse_act(page, code="PDD", act_id="5953887", language="ru", source_url="https://lex.uz/docs/5953887",
                     fetched_at="2026-12-13", structure="points", **kw)


def _by(frags):
    out = {}
    for f in frags:
        out.setdefault(f.article, []).append(f)
    return out


def test_rules_points_resolution_points_and_appendix():
    arts = _by(_parse(FIX.read_text("utf-8")))
    assert [a for a in arts if a[0].isdigit()] == ["1", "2", "3", "4"]
    assert arts["2"][0].text.startswith("На дорогах Республики Узбекистан установлен правосторонний")
    assert arts["2"][0].chapter == "Глава 1. Общие положения"
    # абзац без номера остаётся частью предыдущего пункта
    assert len(arts["4"]) == 2 and arts["4"][1].part == 2
    # пункт самого постановления (скорость) отдельно от пунктов Правил
    assert "70 км/ч" in arts["пост1"][1].text
    # приложение № 3 к Правилам с примечанием (FOOTNOTE)
    assert arts["прил3"][0].article_title.startswith("Условия, при которых запрещается")
    assert any(f.text.startswith("Примечание.") for f in arts["прил3"])
    # приложение № 2 к постановлению (утратившие силу акты) не загружается
    assert not any("№ 370" in f.text for fs in arts.values() for f in fs)


def test_unofficial_banner_marks_whole_document():
    assert all(f.unofficial_translation for f in _parse(FIX.read_text("utf-8")))


def _synthetic(*texts):
    body = '<div class="APPL_BANNER_LANDSCAPE_TITLE"><div name="b" id="b">ПРИЛОЖЕНИЕ № 1 к постановлению</div></div>'
    for i, t in enumerate(texts):
        body += f'<div class="ACT_TEXT"><div name="{i}" id="{i}">{t}</div></div>'
    return body


def test_point_without_space_after_dot():
    arts = _by(_parse(_synthetic("1. Биринчи.", "2.Иккинчи банд матни.")))
    assert arts["2"][0].text == "Иккинчи банд матни."


def test_fails_loudly_on_non_increasing_numbers():
    with pytest.raises(LexuzParseError):
        _parse(_synthetic("1. а", "2. б", "2. снова два"))


def test_fails_loudly_on_missing_point():
    with pytest.raises(LexuzParseError):
        _parse(_synthetic("1. а", "3. в"))


def test_fails_loudly_when_rules_not_found():
    with pytest.raises(LexuzParseError):
        _parse("<html><body><p>Страница не найдена</p></body></html>")


def test_fails_loudly_on_too_few_points():
    with pytest.raises(LexuzParseError):
        _parse(FIX.read_text("utf-8"), min_articles=150)


def test_verifier_cites_pdd_points(tmp_path):
    from src.core.knowledge import store
    from src.core.verifier.citations import check_answer
    con = store.connect(tmp_path / "p.sqlite")
    frags = _parse(FIX.read_text("utf-8"))
    store.replace_act(con, "PDD", "ru", [f.to_dict() for f in frags], {"title": "ПДД"})
    ok = check_answer(con, "[ПДД п. 2 ч. 1] «установлен правосторонний порядок движения»")
    assert ok.ok, ok.errors
    assert ok.warnings  # неофициальный перевод
    assert check_answer(con, "[ПДД пост. 1 ч. 2] «не более 70 км/ч»").ok
    assert check_answer(con, "[ПДД прил. 3 ч. 1] «Тормозные системы»").ok
    assert not check_answer(con, "[ПДД п. 99 ч. 1] нет такого").ok
    assert not check_answer(con, "[ПДД п. 2 ч. 1] «установлен левосторонний порядок движения»").ok
