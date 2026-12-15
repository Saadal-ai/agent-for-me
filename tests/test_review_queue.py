"""Очередь на одобрение и дайджест (уровень B, PLATFORM.md, раздел 10.3)."""
from datetime import datetime, timezone

import pytest
import yaml

from src.core.review_queue import ReviewQueue, digest_cards, digest_due, in_quiet_hours, parse_callback


def utc(h, m=0):
    return datetime(2026, 12, 15, h, m, tzinfo=timezone.utc)  # Ташкент = UTC+5


def test_add_decide_and_no_duplicates(tmp_path):
    rq = ReviewQueue(tmp_path)
    rq.add("ex-gold-0001", kind="claim", title="t", summary="s")
    rq.add("ex-gold-0001", kind="claim", title="t2", summary="s2")
    assert len(rq.pending()) == 1
    assert rq.decide("ex-gold-0001", True)["status"] == "approved"
    assert rq.decide("ex-gold-0001", False)["status"] == "approved"  # решённое не перерешается кнопкой
    assert rq.pending() == []


def test_example_approval_marks_candidates(tmp_path):
    f = tmp_path / "agents/legal/examples/candidates.yaml"
    f.parent.mkdir(parents=True)
    f.write_text(yaml.safe_dump({"candidates": [{"id": "gold-0001", "approved_owner": False}]}), "utf-8")
    rq = ReviewQueue(tmp_path)
    rq.add("ex-gold-0001", kind="example", ref="gold-0001", title="t", summary="s")
    rq.decide("ex-gold-0001", True)
    assert yaml.safe_load(f.read_text("utf-8"))["candidates"][0]["approved_owner"] is True


def test_callback_parsing_is_strict():
    assert parse_callback("rv:ex-gold-0001:y") == ("ex-gold-0001", True)
    assert parse_callback("rv:ex-gold-0001:n") == ("ex-gold-0001", False)
    for bad in ["rv:../../.env:y", "rv:x:yes", "", "rm -rf", "rv:" + "a" * 60 + ":y"]:
        assert parse_callback(bad) is None
    with pytest.raises(ValueError):
        ReviewQueue.__new__(ReviewQueue)._path("../x")


def test_digest_schedule_tashkent():
    kw = dict(digest_time="20:00", quiet_hours="22:00-08:00")
    assert not digest_due(utc(14, 59), last_sent_day=None, **kw)          # 19:59 Ташкент
    assert digest_due(utc(15, 0), last_sent_day=None, **kw)               # 20:00
    assert not digest_due(utc(15, 0), last_sent_day="2026-12-15", **kw)   # уже слали сегодня
    assert not digest_due(utc(17, 30), last_sent_day=None, **kw)          # 22:30: тихие часы
    assert in_quiet_hours(utc(3), "22:00-08:00") is False                  # 08:00: уже не тихо
    assert in_quiet_hours(utc(1), "22:00-08:00") is True                   # 06:00


def test_digest_cards_limit():
    items = [{"id": str(i), "level": "B", "title": "t", "summary": "s"} for i in range(15)]
    assert len(digest_cards(items)) == 10
