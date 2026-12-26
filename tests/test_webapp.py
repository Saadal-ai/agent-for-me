"""Мини-приложение: строгий разбор данных из sendData, расчёты тем же кодом, что src.cli calc, без сети."""
import json
import re
from pathlib import Path

import pytest

from src.transport import webapp
from src.transport.telegram_logic import Config

ROOT = Path(__file__).resolve().parents[1]


def raw(**kw):
    return json.dumps({"v": 1, **kw}, ensure_ascii=False)


def test_ask_becomes_forced_command():
    assert webapp.handle(raw(type="ask", text="Сколько штраф?", agent="legal")) == ("ask", "/legal Сколько штраф?")
    assert webapp.handle(raw(type="ask", text="Пеня\nза 40 дней", agent="finance")) == ("ask", "/finance Пеня за 40 дней")
    assert webapp.handle(raw(type="ask", text="Вопрос без агента")) == ("ask", "Вопрос без агента")


def test_ask_cannot_inject_bot_command():
    what, text = webapp.handle(raw(type="ask", text="/pause", agent="auto"))
    assert what == "ask" and not text.startswith("/")


@pytest.mark.parametrize("bad", [
    "", "не json", json.dumps([1]), raw(type="ask", text=""), raw(type="ask", text="x", agent="root"),
    json.dumps({"v": 2, "type": "ask", "text": "x"}), raw(type="calc", calc="rm -rf", fields={}),
    raw(type="calc", calc="ndfl", fields=[1]), raw(type="other"), raw(type="ask", text="x" * 5000),
])
def test_bad_data_is_rejected_politely(bad):
    what, text = webapp.handle(bad)
    assert what == "reply" and "неверные данные" in text


@pytest.mark.parametrize("fields", [
    {"income": -5}, {"income": "abc"}, {"income": True}, {"income": 10**15}, {"income": 1000, "kind": "evil"},
])
def test_calc_field_validation(fields):
    what, text = webapp.handle(raw(type="calc", calc="ndfl", fields=fields))
    assert what == "reply" and "неверные данные" in text


def test_ndfl_same_as_core():
    from src.core.tools import personal_tax as pt
    what, text = webapp.handle(raw(type="calc", calc="ndfl", fields={"income": "10 000 000"}))
    assert what == "reply"
    assert f"Итого: {pt.ndfl(10_000_000).amount:,}".replace(",", " ") in text
    assert "Не проверено специалистом" in text and "NK" in text


@pytest.mark.parametrize("name,fields", [
    ("penya", {"unpaid": 2_500_000, "due": "2026-10-01", "paid": "2026-11-10"}),
    ("property", {"value": 500_000_000, "area": "54,5", "months": 12, "village": False}),
    ("payroll", {"gross": 6_000_000, "category": "general"}),
    ("turnover", {"turnover": 50_000_000, "category": "ip_selfemployed"}),
    ("vat-from-gross", {"gross": 1_120_000}),
    ("alimony", {"income": 8_000_000, "children": 2}),
])
def test_every_calc_runs(name, fields):
    what, text = webapp.handle(raw(type="calc", calc=name, fields=fields))
    assert what == "reply" and text.startswith("🧮") and "Итого:" in text, text


def test_frontend_calcs_match_backend():
    js = (ROOT / "webapp" / "topics.js").read_text("utf-8")
    block = js.split("window.CALCS", 1)[1]
    names = set(re.findall(r'^  "([a-z-]+)": \{', block, re.M))
    assert names == set(webapp.CALCS)
    for calc in re.findall(r'calcs: \[([^\]]*)\]', js):
        assert set(re.findall(r'"([a-z-]+)"', calc)) <= set(webapp.CALCS)


def test_frontend_has_no_secrets_or_norm_texts():
    for p in (ROOT / "webapp").iterdir():
        text = p.read_text("utf-8")
        assert "TELEGRAM_BOT_TOKEN" not in text and not re.search(r"\d{8,10}:[A-Za-z0-9_-]{30,}", text)


def test_webapp_url_must_be_https():
    assert Config(webapp_url="http://x.example").webapp is None
    assert Config().webapp is None
    assert Config(webapp_url="https://x.example/app/").webapp == "https://x.example/app/"


def test_calc_answer_in_uzbek():
    what, text = webapp.handle(raw(type="calc", calc="vat-from-gross", fields={"gross": 1_120_000}, lang="uz"))
    assert what == "reply" and "Jami:" in text and "so'm" in text and "Mutaxassis tekshirmagan" in text
    what, text = webapp.handle(raw(type="calc", calc="vat-from-gross", fields={"gross": 1_120_000}, lang="xx"))
    assert "Итого:" in text


def test_frontend_topics_have_uzbek():
    js = (ROOT / "webapp" / "topics.js").read_text("utf-8")
    assert js.count("title_uz:") == js.count("title:") and js.count("ask_uz:") == js.count("ask:")
    assert js.count("label_uz:") == js.count("label:")


def test_question_is_echoed_to_chat_without_command():
    for agent in webapp.AGENTS:
        what, text = webapp.handle(raw(type="ask", text="Какой штраф?", agent=agent))
        assert what == "ask" and webapp.echo(text) == "📱 Вопрос из приложения:\nКакой штраф?"


def test_page_sends_without_init_data():
    """Кнопка клавиатуры открывает страницу с пустым initData: по нему нельзя решать, что мы вне Telegram."""
    js = (ROOT / "webapp" / "app.js").read_text("utf-8")
    line = next(x for x in js.splitlines() if "const inTelegram" in x)
    assert "tg.platform" in line
