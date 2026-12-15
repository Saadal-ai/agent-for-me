"""Исследовательский сервис: схема JSON, белый список T1, правила запросов владельцу, дайджест."""
import json
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

from src.core import research
from src.core.review_queue import ReviewQueue, digest_cards

ROOT = Path(__file__).resolve().parents[1]


def _root(tmp_path: Path) -> Path:
    (tmp_path / "config").mkdir()
    shutil.copy(ROOT / "config/trust_tiers.yaml", tmp_path / "config/trust_tiers.yaml")
    (tmp_path / "knowledge").mkdir()
    return tmp_path


SRC = {"url": "https://lex.uz/docs/6445145", "gives": "Конституция", "tier": "T1", "terms": "открыто",
       "risk": "нет", "why": "неприкосновенность жилища"}
REQ = {"topic": "Комментарий к НК", "need": "комментарий к Налоговому кодексу, 2020+", "why": "толкование ст. 212",
       "substitutes": "учебник налогового права", "urgency": "low"}


def test_validate_rejects_extra_and_http():
    s, r, err = research.validate({"sources": [dict(SRC, url="http://lex.uz/x"), dict(SRC, extra="1")], "requests": [REQ]})
    assert s == [] and len(r) == 1 and len(err) == 2
    assert research.validate({"run": "rm -rf"})[2]


def test_whitelist_auto_and_owner_review(tmp_path):
    root = _root(tmp_path)
    rq = ReviewQueue(root)
    a = research.propose_source(root, SRC, rq)
    assert a["status"] == "accepted_auto" and not rq.pending()
    b = research.propose_source(root, dict(SRC, url="https://example.com/book", tier="T2"), rq)
    assert b["status"] == "pending" and rq.pending()[0]["kind"] == "source"
    rq.decide(b["id"], False)
    items = json.loads((root / research.CANDIDATES_JSON).read_text("utf-8"))
    assert {i["status"] for i in items} == {"accepted_auto", "rejected_owner"}
    assert "rejected_owner" in (root / research.CANDIDATES_MD).read_text("utf-8")
    # поддомен-обманка не проходит белый список
    assert not research.is_whitelisted("https://lex.uz.evil.com/x", research.whitelist(root))
    assert research.is_whitelisted("https://www.lex.uz/docs/1", research.whitelist(root))


def test_request_rules(tmp_path):
    root = _root(tmp_path)
    rq = ReviewQueue(root)
    now = datetime(2026, 12, 15, tzinfo=timezone.utc)
    card, _ = research.request_owner(root, REQ, rq, now)
    assert card and card["kind"] == "request"
    again, why = research.request_owner(root, REQ, rq, now + timedelta(days=3))
    assert again is None and "14" in why
    rq.decide(card["id"], False)
    later, why = research.request_owner(root, REQ, rq, now + timedelta(days=30))
    assert later is None and "нет" in why


def test_digest_limits_requests(tmp_path):
    items = [{"id": f"r{i}", "kind": "request", "level": "B", "title": "t", "summary": "s"} for i in range(5)]
    items += [{"id": "e1", "kind": "example", "level": "B", "title": "t", "summary": "s"}]
    ids = [rid for _, rid in digest_cards(items)]
    assert ids == ["r0", "r1", "r2", "e1"]
