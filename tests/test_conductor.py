"""Дирижёр без модели: маршруты, срочность, вне области, приоритет срочных в очереди."""
import json
from pathlib import Path

import pytest

from src.core.knowledge import store
from src.core.queue import Queue

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / store.DEFAULT_DB
needs_db = pytest.mark.skipif(not DB.exists(), reason="локальной базы законов нет")


def test_urgent_tasks_first(tmp_path):
    q = Queue(tmp_path)
    q.enqueue("обычный вопрос")
    q.enqueue("меня задержали", extra={"route": {"urgent": True}})
    assert q.next_task()["question"] == "меня задержали"


@needs_db
def test_router_gold_train_dev_accuracy():
    from src.core.conductor import route
    con = store.connect(DB)
    rows = [json.loads(x) for x in (ROOT / "tests/router_gold/router_gold.jsonl").read_text("utf-8").splitlines()]
    rows = [r for r in rows if r["split"] in ("train", "dev")]
    ok = sum(route(con, r["text"]).domain == r["domain"] for r in rows)
    assert ok / len(rows) >= 0.95, f"{ok}/{len(rows)}"


@needs_db
def test_urgent_and_out_of_scope_rules():
    from src.core.conductor import route
    con = store.connect(DB)
    assert route(con, "Меня сейчас задержали, а у меня ещё вопрос по налогам").agent == "legal"
    assert route(con, "Меня сейчас задержали, а у меня ещё вопрос по налогам").urgent
    r = route(con, "Как рассчитать НДС за квартал?")
    assert r.agent == "finance" and r.domain == "business_tax" and not r.out_of_scope
    r = route(con, "Как сделать проводку по закупке материалов?")
    assert (r.agent, r.domain) == ("finance", "accounting") and not r.out_of_scope  # НСБУ 21 загружен 16.12.2026
    r = route(con, "Возьму ли кредит в банке под 20%?")
    assert r.out_of_scope and r.domain == "finance"
    assert route(con, "Ertaga ob-havo qanday bo'ladi?").out_of_scope


@needs_db
def test_telegram_out_of_scope_not_queued_but_forced_works(tmp_path):
    import shutil
    from src.transport.telegram_logic import Config, State, handle_text
    (tmp_path / "knowledge/laws").mkdir(parents=True)
    shutil.copy(DB, tmp_path / store.DEFAULT_DB)
    st, q, cfg = State(tmp_path), Queue(tmp_path), Config(enabled=True)
    assert "вне моей области" in handle_text("Какая погода завтра?", state=st, queue=q, cfg=cfg)
    assert q.pending() == []
    handle_text("/legal Какая погода завтра?", state=st, queue=q, cfg=cfg)
    assert len(q.pending()) == 1
    reply = handle_text("Мне пришла повестка к следователю", state=st, queue=q, cfg=cfg)
    assert "срочный" in reply
