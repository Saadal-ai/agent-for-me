"""Русский текст lex.uz отстаёт от узбекского (23.12.2026): признаки, предупреждения, склеенные пункты."""
import sqlite3
from pathlib import Path

import pytest

from src.core.acquisition.lexuz_parse import STD_POINT_RE, match_article
from src.core.knowledge import store
from src.core.knowledge.ru_lag import describe, ru_lag
from src.core.verifier.citations import check_answer

UZ = "(1-модда Ўзбекистон Республикасининг 2026 йил 11 декабрдаги ЎРҚ-{}-сонли Қонуни таҳририда)"


def _con(rows):
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE fragments (id INTEGER PRIMARY KEY, code, article, part, language, notes)")
    con.executemany("INSERT INTO fragments (code, article, part, language, notes) VALUES (?,?,?,?,?)", rows)
    return con


def test_signals(tmp_path):
    con = _con([("X", "1", 1, "ru", ""), ("X", "1", 1, "uz", UZ.format(1205)),
                ("X", "2", 1, "ru", ""), ("X", "2", 1, "uz", ""), ("X", "2", 2, "uz", ""),
                ("X", "3", 1, "uz", ""), ("X", "4", 1, "ru", ""),
                ("X", "5", 1, "ru", "в редакции Закона № ЗРУ-1151"), ("X", "5", 1, "uz", UZ.format(1151)),
                ("X", "6", 1, "ru", "№ 03/25/1051/0278"), ("X", "6", 1, "uz", UZ.format(1051)),
                ("Y", "1", 1, "uz", UZ.format(1205))])
    lag = ru_lag(con, "X", path=tmp_path / "no.yaml")
    assert {a: i["kind"] for a, i in lag.items()} == {"1": "acts", "2": "more_parts", "3": "uz_only", "4": "ru_only"}
    assert lag["1"]["acts"] == [1205] and "1205" in describe(lag["1"])
    assert ru_lag(con, "Y") == {}  # акт только на узбекском: отставать нечему


def test_skip_file(tmp_path):
    skip = tmp_path / "s.yaml"
    skip.write_text('in_ru_already:\n  X: [1205]\nsame_content:\n  X: ["2"]\n', "utf-8")
    con = _con([("X", "1", 1, "ru", ""), ("X", "1", 1, "uz", UZ.format(1205)),
                ("X", "2", 1, "ru", ""), ("X", "2", 1, "uz", ""), ("X", "2", 2, "uz", "")])
    assert ru_lag(con, "X", path=skip) == {}


def test_glued_points_and_heading_typo():
    assert STD_POINT_RE.match("\u200e\u200e53. Регистрирующие органы").group(1) == "53"
    assert STD_POINT_RE.match("58^3.Чакана савдо").group(1) == "58^3"
    assert STD_POINT_RE.match("2.1. Подпункт") is None
    assert match_article("Стать 419^25. Сроки рассмотрения")[0] == "419^25"
    assert match_article("Стать партнёром") is None


@pytest.fixture(scope="module")
def con():
    if not Path("knowledge/laws/laws.sqlite").exists():
        pytest.skip("нет базы законов")
    c = store.connect()
    if not store.loaded_acts(c):
        pytest.skip("база законов пуста")
    return c


def test_real_base(con):
    assert 1205 in ru_lag(con, "NK", "110")["110"]["acts"]
    assert ru_lag(con, "AVTO", "67")["67"]["kind"] == "ru_only"
    assert not ru_lag(con, "NK", "381") and not ru_lag(con, "KoAP")
    assert store.get_part(con, "REGB", "53", language="ru") and store.get_part(con, "GPK", "419^25", language="ru")


def test_check_warns_only_for_russian_text(con):
    ru = check_answer(con, "Пеня считается так [НК ст. 110 ч. 12].")
    uz = check_answer(con, "Пеня не больше налога [НК ст. 110 ч. 12 (uz)].")
    assert ru.ok and any("отстал" in w for w in ru.warnings)
    assert uz.ok and not any("отстал" in w for w in uz.warnings)
