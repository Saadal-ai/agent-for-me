"""Короткая версия ответа для Telegram (17.12.2026, сравнение с Opus): числа и ссылки только из полного ответа."""
from pathlib import Path

import pytest

from src.core.acquisition.lexuz_parse import parse_act
from src.core.knowledge import store
from src.core.verifier.citations import check_short, numbers
from src.core.verifier.gate import pick_short
from src.transport.telegram_logic import full_answer

FIX = Path(__file__).parent / "fixtures" / "koap_ru_289_290.html"
FULL = ("Личный досмотр проводит лицо того же пола [КоАП ст. 289 ч. 2] «в присутствии двух понятых того же пола» [T1]. "
        "Штраф 2 200 000 сум, жалоба 10 дней. [?] практический совет.\n")
SHORT = ("**Нет, без понятых нельзя.**\n1. Попросите двух понятых.\n2. Жалоба 10 дней, штраф до 2 200 000 сум.\n"
         "Основания: [КоАП ст. 289 ч. 2]\nНе проверено специалистом. Подробный разбор с цитатами: /full\n")


@pytest.fixture()
def con(tmp_path):
    c = store.connect(tmp_path / "t.sqlite")
    frags = parse_act(FIX.read_text("utf-8"), code="KoAP", act_id="97661", language="ru",
                      source_url="https://lex.uz/docs/97661", fetched_at="2026-12-13")
    store.replace_act(c, "KoAP", "ru", [f.to_dict() for f in frags], {"title": "КоАП"})
    return c


def test_numbers_join_thousands_skip_list_and_cites():
    assert numbers("1. Штраф 2 200 000 сум за 15 дней [КоАП ст. 128^3 ч. 2]") == {"2200000", "15"}


def test_short_passes(con):
    r = check_short(con, SHORT, FULL)
    assert r.ok, r.errors


def test_short_new_number_tag_and_cite_fail(con):
    r = check_short(con, SHORT.replace("10 дней", "30 дней") + "[?]\n[КоАП ст. 290 ч. 1]\n", FULL)
    text = " ".join(r.errors)
    assert "30" in text and "[T1]/[?]" in text and "290" in text


def test_short_too_long(con):
    r = check_short(con, SHORT + "а" * 3600, FULL)
    assert any("длиннее" in e for e in r.errors)


def test_pick_short_prefers_short_and_falls_back(tmp_path):
    (tmp_path / "outbox").mkdir()
    assert pick_short(tmp_path, "T1", FULL) == (FULL, {"short": "missing"})
    (tmp_path / "outbox" / "T1.tg.md").write_text(SHORT, "utf-8")
    out, info = pick_short(tmp_path, "T1", FULL)  # базы нет (первая установка): отдаём короткую
    assert out == SHORT and info["short"] == "no_db"


def test_full_command(tmp_path):
    out = tmp_path / "outbox"
    out.mkdir()
    assert "нет" in full_answer(tmp_path).lower()
    (out / "T9.md").write_text(FULL, "utf-8")
    (out / "T9.tg.md").write_text(SHORT, "utf-8")
    assert full_answer(tmp_path) == FULL
    assert full_answer(tmp_path, "T9") == FULL
    assert "не понял" in full_answer(tmp_path, "../etc").lower()


def test_short_may_name_articles_in_prose(con):
    short = "**Нет, без понятых нельзя** (статья 289 КоАП).\nЖалоба 10 дней.\nНе проверено специалистом.\n"
    r = check_short(con, short, FULL)
    assert r.ok, r.errors
    r = check_short(con, short.replace("289", "290"), FULL)
    assert any("290" in e for e in r.errors)
