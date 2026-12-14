"""Telegram-транспорт без сети: очередь, команды, только владелец, PAUSE, лимиты, токен не утекает."""
import asyncio
import logging

import pytest

from src.core.llm.session_backend import RunResult, build_command, child_env
from src.core.queue import Queue
from src.transport.telegram_logic import (Config, RedactFilter, Secrets, State, handle_text, is_owner,
                                          log_stranger, process_one, read_dotenv, split_message)

TOKEN = "123456:TEST-token-not-real"


@pytest.fixture()
def env(tmp_path):
    st = State(tmp_path)
    st.cli_path = "claude"  # мок: CLI «найден»
    return tmp_path, Queue(tmp_path), st, Config(enabled=True, max_attempts=2, max_auto_runs_per_day=2)


def test_secrets_required_and_owner_check():
    with pytest.raises(ValueError):
        Secrets.from_env({"TELEGRAM_BOT_TOKEN": TOKEN})
    s = Secrets.from_env({"TELEGRAM_BOT_TOKEN": TOKEN, "TELEGRAM_OWNER_ID": "42"})
    assert is_owner(42, s) and not is_owner(43, s) and not is_owner(None, s)
    assert s.claude_bin == "claude"


def test_read_dotenv(tmp_path):
    p = tmp_path / ".env"
    p.write_text("# c\nTELEGRAM_BOT_TOKEN='abc'\nTELEGRAM_OWNER_ID=7\n", "utf-8")
    assert read_dotenv(p) == {"TELEGRAM_BOT_TOKEN": "abc", "TELEGRAM_OWNER_ID": "7"}


def test_question_goes_to_queue(env):
    root, q, st, cfg = env
    reply = handle_text("Меня остановили, что делать?", state=st, queue=q, cfg=cfg)
    assert "Принял" in reply
    tasks = q.pending()
    assert len(tasks) == 1 and tasks[0]["question"] == "Меня остановили, что делать?"
    assert (root / "work" / "queue" / f"{tasks[0]['id']}.json").exists()


def test_legal_command_and_unknown(env):
    _, q, st, cfg = env
    handle_text("/legal штраф за телефон", state=st, queue=q, cfg=cfg)
    assert q.pending()[0]["question"] == "штраф за телефон"
    assert "Не знаю" in handle_text("/rm -rf", state=st, queue=q, cfg=cfg)
    assert len(q.pending()) == 1


def test_pause_resume_creates_and_removes_file(env):
    root, q, st, cfg = env
    handle_text("/pause", state=st, queue=q, cfg=cfg)
    assert (root / "PAUSE").exists() and st.paused
    assert "пауза" in handle_text("/status", state=st, queue=q, cfg=cfg)
    handle_text("/resume", state=st, queue=q, cfg=cfg)
    assert not (root / "PAUSE").exists()


def test_stranger_only_counted(tmp_path):
    st = State(tmp_path)
    log_stranger(tmp_path, st)
    log_stranger(tmp_path, st)
    text = (tmp_path / "logs" / "telegram_strangers.json").read_text("utf-8")
    assert st.strangers == 2 and ": 2" in text


def _run(coro):
    return asyncio.run(coro)


def test_worker_success_sends_answer_and_moves_to_done(env):
    root, q, st, cfg = env
    q.enqueue("вопрос")
    sent = []

    async def runner(tid):
        return RunResult(True, answer="ответ " + "x" * 5000)

    async def send(t):
        sent.append(t)

    assert _run(process_one(root=root, queue=q, state=st, cfg=cfg, runner=runner, send=send)) == "done"
    assert len(sent) == 2 and not q.pending() and len(list((root / "work" / "done").glob("*.json"))) == 1


def test_worker_retry_then_fail(env):
    root, q, st, cfg = env
    cfg.max_auto_runs_per_day = 10
    q.enqueue("вопрос")
    sent = []

    async def runner(tid):
        return RunResult(False, error="лимит")

    async def send(t):
        sent.append(t)

    kw = dict(root=root, queue=q, state=st, cfg=cfg, runner=runner, send=send)
    assert _run(process_one(**kw)) == "retry"
    assert "поставил в очередь" in sent[-1]
    assert _run(process_one(**kw)) == "failed"
    assert not q.pending()


def test_worker_respects_pause_and_daily_limit(env):
    root, q, st, cfg = env
    q.enqueue("в1")

    async def runner(tid):
        return RunResult(True, answer="ok")

    async def send(t):
        pass

    kw = dict(root=root, queue=q, state=st, cfg=cfg, runner=runner, send=send)
    (root / "PAUSE").write_text("x", "utf-8")
    assert _run(process_one(**kw)) == "paused"
    (root / "PAUSE").unlink()
    st.runs_today = cfg.max_auto_runs_per_day
    assert _run(process_one(**kw)) == "limit"


def test_command_uses_narrow_profile_and_no_question_text():
    cmd = build_command("claude", "T1")
    assert cmd[:2] == ["claude", "-p"]
    for flag in ("--settings", "--setting-sources", "--permission-mode", "--max-turns", "--no-session-persistence"):
        assert flag in cmd
    assert cmd[cmd.index("--permission-mode") + 1] == "dontAsk"
    assert cmd[cmd.index("--setting-sources") + 1] == "local"
    assert "work/queue/T1.json" in cmd[2]


def test_child_env_has_no_telegram_secrets(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", TOKEN)
    assert "TELEGRAM_BOT_TOKEN" not in child_env()


def test_token_redacted_in_logs(caplog):
    log = logging.getLogger("t")
    log.addFilter(RedactFilter(TOKEN))
    with caplog.at_level(logging.INFO):
        log.info("url https://api.telegram.org/bot%s/getUpdates", TOKEN)
    assert TOKEN not in caplog.text and "<TOKEN>" in caplog.text


def test_split_message():
    parts = split_message("a\n" * 3000, limit=100)
    assert all(len(p) <= 100 for p in parts) and "".join(parts) == "a\n" * 3000


def test_auto_settings_profile_is_narrow():
    import json
    from pathlib import Path
    s = json.loads((Path(__file__).resolve().parents[1] / ".claude" / "settings.auto.json").read_text("utf-8"))
    allow, deny = s["permissions"]["allow"], s["permissions"]["deny"]
    assert s["permissions"]["defaultMode"] == "dontAsk"
    assert not any(a.startswith("Bash(git") or a == "Bash" for a in allow)
    assert all(a.startswith(("Read(", "Edit(./outbox", "Edit(./learning", "Edit(./work", "Edit(./logs",
                             "Bash(.venv/Scripts/python.exe -X utf8 -m src.cli", "Bash(python -X utf8 -m src.cli",
                             "Skill", "Agent")) for a in allow)
    assert "WebFetch" in deny and "Read(./.env)" in deny


def test_cli_name_from_env_and_alias():
    base = {"TELEGRAM_BOT_TOKEN": TOKEN, "TELEGRAM_OWNER_ID": "1"}
    assert Secrets.from_env({**base, "CLAUDE_CLI": "D:/x/claude.exe"}).claude_bin == "D:/x/claude.exe"
    assert Secrets.from_env({**base, "CLAUDE_BIN": "old.exe"}).claude_bin == "old.exe"


def test_find_cli_with_mock(tmp_path):
    from src.transport.telegram_logic import find_cli
    assert find_cli("claude", which=lambda n: None) is None
    assert find_cli("claude", which=lambda n: "C:/bin/claude.exe") == "C:/bin/claude.exe"
    exe = tmp_path / "claude.exe"
    assert find_cli(str(exe)) is None
    exe.write_text("x", "utf-8")
    assert find_cli(str(exe)) == str(exe)


def test_no_cli_keeps_queue_and_says_so(env):
    root, q, st, cfg = env
    st.cli_path = None
    reply = handle_text("вопрос", state=st, queue=q, cfg=cfg)
    assert "CLI не найден" in reply and len(q.pending()) == 1
    assert "CLI не найден" in handle_text("/status", state=st, queue=q, cfg=cfg)

    async def runner(tid):  # не должен вызываться
        raise AssertionError

    async def send(t):
        pass

    assert _run(process_one(root=root, queue=q, state=st, cfg=cfg, runner=runner, send=send)) == "no_cli"
    assert q.pending()[0]["status"] == "queued"
