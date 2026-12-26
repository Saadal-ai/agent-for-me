"""Мост ПК ↔ Telegram Serverless без сети: разбор вывода, команды, приём вопросов, ответ в облако."""
import asyncio
import json

import pytest

from src.core.llm.session_backend import RunResult
from src.core.queue import Queue
from src.transport import cloud_relay
from src.transport.telegram_logic import Config, State, handle_text, process_one


class FakeCloud:
    def __init__(self, items=None):
        self.calls, self.items = [], items or []

    def __call__(self, payload):
        self.calls.append(payload)
        op = payload["op"]
        out = {"op": op, "items": self.items} if op == "pull" else {"op": op, "updated": True, "allowed": 2, "requeued": 0}
        return "Running tasks/relay...\nRELAY_JSON:" + json.dumps(out, ensure_ascii=False) + "\nDone in 12ms\n"


def test_parse_output():
    assert cloud_relay.parse_output('x\nRELAY_JSON:{"op":"pull","items":[]}\nok') == {"op": "pull", "items": []}
    for bad in ("", "no marker", "RELAY_JSON:not json", "RELAY_JSON:[1]"):
        with pytest.raises(cloud_relay.RelayFailed):
            cloud_relay.parse_output(bad)


def test_pull_filters_bad_items_and_allow():
    fake = FakeCloud([{"id": 1, "userId": 7, "text": "вопрос"}, {"id": "x", "userId": 7, "text": "a"}, {"id": 2}])
    r = cloud_relay.CloudRelay(fake)
    assert [x["id"] for x in r.pull()] == [1]
    assert r.allow({8, 7}) == 2 and fake.calls[-1] == {"op": "allow", "ids": [7, 8]}


def test_question_text_forces_agent_and_strips_commands():
    assert cloud_relay.question_text({"text": "//pause\nштраф  за скорость", "agent": "legal"}) == "/legal pause штраф за скорость"
    assert cloud_relay.question_text({"text": "вопрос", "agent": "auto"}) == "вопрос"


def test_intake_then_answer_goes_back_to_cloud(tmp_path):
    st = State(tmp_path); st.cli_path = "claude"
    q, cfg = Queue(tmp_path), Config(enabled=True)
    fake = FakeCloud()
    relay = cloud_relay.CloudRelay(fake)
    items = [{"id": 5, "userId": 77, "text": "Мой телефон +998 90 123 45 67, меня остановил инспектор, что делать?", "agent": "legal"}]
    n = cloud_relay.intake(relay, items, lambda text, extra, uid: handle_text(text, state=st, queue=q, cfg=cfg,
                                                                               chat_id=uid, extra=extra))
    assert n == 1
    task = q.pending()[0]
    assert task["cloud_id"] == 5 and task["source"] == "miniapp" and task["chat_id"] == 77
    assert "123 45 67" not in task["question"]

    sent, pushed = [], []

    async def runner(_):
        return RunResult(True, "Коротко: ответ [T1]", "")

    async def send(text, chat):
        sent.append(chat)

    async def on_finish(t, ok, answer):
        pushed.append(relay.push(t["cloud_id"], ok, answer, t.get("question")))

    assert asyncio.run(process_one(root=tmp_path, queue=q, state=st, cfg=cfg, runner=runner, send=send,
                                   on_finish=on_finish)) == "done"
    assert sent == [77, 77] and pushed == [True]
    push = fake.calls[-1]
    assert push["op"] == "push" and push["id"] == 5 and push["ok"] is True and "123 45 67" not in push["question"]


def test_cli_runner_needs_npx(tmp_path, monkeypatch):
    monkeypatch.setattr(cloud_relay.shutil, "which", lambda _: None)
    with pytest.raises(cloud_relay.RelayFailed):
        cloud_relay.cli_runner(tmp_path, "app1:secret")


def test_relay_off_by_default():
    assert Config().cloud_relay is False


def test_cloud_has_no_update_handlers():
    """В облаке нет handlers/: иначе Telegram отдаст обновления облаку (вебхук) и long polling ПК перестанет работать."""
    from pathlib import Path
    root = Path(__file__).resolve().parents[1] / "serverless" / "tgcloud"
    assert (root / "endpoints" / "ask.js").exists() and not (root / "handlers").exists()
