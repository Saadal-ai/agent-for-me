"""core/llm: один интерфейс, два бэкенда; переход A → B только конфигурацией (CLAUDE.md, раздел 1)."""
import asyncio
import json
import py_compile
from pathlib import Path

import pytest

from src.core import llm
from src.core.llm import ApiBackend, RunResult, SessionBackend, get_backend, read_mode
from src.core.queue import Queue

ROOT = Path(__file__).resolve().parents[1]


def _mode(tmp_path, mode):
    (tmp_path / "config").mkdir(exist_ok=True)
    (tmp_path / "config" / "mode.yaml").write_text(f"mode: {mode}\n", "utf-8")


def test_mode_switch_is_config_only(tmp_path):
    _mode(tmp_path, "claude_code_only")
    b = get_backend(tmp_path, which=lambda n: None)
    assert isinstance(b, SessionBackend) and b.name == "session"
    _mode(tmp_path, "api")
    assert isinstance(get_backend(tmp_path, claude_bin="x"), ApiBackend)
    _mode(tmp_path, "gpt")
    with pytest.raises(ValueError):
        get_backend(tmp_path)
    assert read_mode(tmp_path / "nothing") == "claude_code_only"


def test_project_mode_is_a():
    assert read_mode(ROOT) == "claude_code_only"


def test_session_backend_without_cli(tmp_path):
    b = SessionBackend(tmp_path, which=lambda n: None)
    ok, why = b.available()
    assert not ok and "не найден" in why
    res = asyncio.run(b.run("T1"))
    assert not res.ok and "не найден" in res.error


def test_session_backend_runs_task_via_claude(tmp_path, monkeypatch):
    calls = []

    async def fake_run_task(root, cli, task_id, *, timeout_s, max_turns):
        calls.append((cli, task_id, timeout_s, max_turns))
        return RunResult(True, answer="ответ")

    monkeypatch.setattr(llm, "run_task", fake_run_task)
    b = SessionBackend(tmp_path, which=lambda n: "C:/bin/claude.exe", timeout_s=60, max_turns=5)
    assert b.available()[0]
    assert asyncio.run(b.run("T2")).answer == "ответ"
    assert calls == [("C:/bin/claude.exe", "T2", 60, 5)]


def test_api_backend_stub_and_anonymized_payload(tmp_path):
    q = Queue(tmp_path)
    task = q.enqueue("вопрос")
    # даже если в файл задачи попали данные в обход очереди, наружу они не уходят
    p = tmp_path / "work" / "queue" / f"{task['id']}.json"
    t = json.loads(p.read_text("utf-8"))
    t["question"] = "инспектор Каримов, тел. +998 90 123 45 67"
    p.write_text(json.dumps(t, ensure_ascii=False), "utf-8")
    b = ApiBackend(tmp_path)
    pay = b.payload(task["id"])
    assert "Каримов" not in pay["question"] and "[ТЕЛЕФОН]" in pay["question"]
    assert not b.available()[0]
    assert not asyncio.run(b.run(task["id"])).ok


def test_bot_goes_through_core_llm_only():
    src = (ROOT / "scripts" / "telegram_bot.py").read_text("utf-8")
    assert "from src.core.llm import get_backend" in src
    assert "session_backend" not in src and "run_task" not in src
    py_compile.compile(str(ROOT / "scripts" / "telegram_bot.py"), doraise=True)
