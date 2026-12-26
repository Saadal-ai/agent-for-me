"""Telegram-транспорт без сети: очередь, команды, только владелец, PAUSE, лимиты, токен не утекает."""
import asyncio
import json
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

    async def send(t, chat=None):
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

    async def send(t, chat=None):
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

    async def send(t, chat=None):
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

    async def send(t, chat=None):
        pass

    assert _run(process_one(root=root, queue=q, state=st, cfg=cfg, runner=runner, send=send)) == "no_cli"
    assert q.pending()[0]["status"] == "queued"


# --- привязка двух разрешённых аккаунтов по имени (решение владельца 14.12.2026) ---

def _two(tmp_path, paired=""):
    from src.transport.telegram_logic import update_dotenv
    envp = tmp_path / "dotenv_test"
    update_dotenv(envp, "TELEGRAM_BOT_TOKEN", TOKEN)
    update_dotenv(envp, "TELEGRAM_ALLOWED_USERNAMES", "@Nonideality, andyaiien")
    if paired:
        update_dotenv(envp, "TELEGRAM_ALLOWED_IDS", paired)
    return envp, Secrets.from_env(read_dotenv(envp))


def test_pairing_on_first_start_writes_id(tmp_path):
    from src.transport.telegram_logic import authorize, pair
    envp, s = _two(tmp_path)
    assert s.allowed_usernames == ["nonideality", "andyaiien"] and not s.allowed_ids
    # до /start: имя разрешено, но обычное сообщение не привязывает
    assert authorize(s, user_id=100, username="nonideality", chat_id=100, text="привет") == "stranger"
    assert authorize(s, user_id=100, username="NonIdeality", chat_id=100, text="/start") == "pair"
    pair(s, user_id=100, username="NonIdeality", env_path=envp)
    assert authorize(s, user_id=100, username="nonideality", chat_id=100, text="вопрос") == "allowed"
    env = read_dotenv(envp)
    assert env["TELEGRAM_ALLOWED_IDS"] == "nonideality:100" and env["TELEGRAM_BOT_TOKEN"] == TOKEN
    # после перезапуска бота привязка читается из файла
    s2 = Secrets.from_env(env)
    assert s2.allowed_ids == {100} and is_owner(100, s2)


def test_pairing_once_per_name_and_username_change(tmp_path):
    from src.transport.telegram_logic import authorize, pair
    envp, s = _two(tmp_path, paired="nonideality:100")
    # кто-то другой занял имя: не пускаем, имя уже привязано
    assert authorize(s, user_id=999, username="nonideality", chat_id=999, text="/start") == "stranger"
    # владелец сменил имя: доступ по id остаётся
    assert authorize(s, user_id=100, username="new_name", chat_id=100, text="/status") == "allowed"
    assert authorize(s, user_id=100, username=None, chat_id=100, text="вопрос") == "allowed"
    # второй аккаунт привязывается отдельно, первый не теряется
    pair(s, user_id=200, username="andyaiien", env_path=envp)
    assert read_dotenv(envp)["TELEGRAM_ALLOWED_IDS"] == "nonideality:100,andyaiien:200"
    # уже привязанный id не может занять второе имя
    pair(s, user_id=100, username="andyaiien", env_path=envp)
    assert s.paired == {"nonideality": 100, "andyaiien": 200}


def test_strangers_groups_and_unknown_names(tmp_path):
    from src.transport.telegram_logic import authorize
    _, s = _two(tmp_path, paired="nonideality:100")
    assert authorize(s, user_id=5, username="someone", chat_id=5, text="/start") == "stranger"
    assert authorize(s, user_id=6, username=None, chat_id=6, text="/start") == "stranger"
    assert authorize(s, user_id=None, username="andyaiien", chat_id=1, text="/start") == "stranger"
    # только личный чат: из группы ни привязки, ни ответов
    assert authorize(s, user_id=7, username="andyaiien", chat_id=-100123, text="/start") == "stranger"
    assert authorize(s, user_id=100, username="nonideality", chat_id=-100123, text="вопрос") == "stranger"


def test_update_dotenv_keeps_other_lines(tmp_path):
    from src.transport.telegram_logic import update_dotenv
    p = tmp_path / "dotenv_test"
    p.write_text("# комментарий\nCLAUDE_CLI=claude\nTELEGRAM_ALLOWED_IDS=old:1\n", "utf-8")
    update_dotenv(p, "TELEGRAM_ALLOWED_IDS", "a:2")
    assert p.read_text("utf-8") == "# комментарий\nCLAUDE_CLI=claude\nTELEGRAM_ALLOWED_IDS=a:2\n"


def test_answer_goes_to_asker(env):
    root, q, st, cfg = env
    handle_text("вопрос", state=st, queue=q, cfg=cfg, chat_id=200)
    sent = []

    async def runner(tid):
        return RunResult(True, answer="ответ")

    async def send(t, chat=None):
        sent.append((t, chat))

    assert _run(process_one(root=root, queue=q, state=st, cfg=cfg, runner=runner, send=send)) == "done"
    assert sent == [("ответ", 200)]


def test_queue_and_telegram_anonymize_question(env):
    root, q, st, cfg = env
    reply = handle_text("Инспектор Каримов А.Б. забрал права, мой телефон +998 90 123 45 67", state=st, queue=q,
                        cfg=cfg, chat_id=1)
    task = q.pending()[0]
    assert "Каримов" not in task["question"] and "123 45 67" not in task["question"]
    assert "[ФИО]" in task["question"] and task["redacted"] == {"ТЕЛЕФОН": 1, "ФИО": 1}
    raw = (root / "work" / "queue" / f"{task['id']}.json").read_text("utf-8")
    assert "Каримов" not in raw
    assert "убрал персональные данные" in reply


def test_session_backend_scrubs_learning(tmp_path):
    from src.core.llm.session_backend import scrub_learning
    (tmp_path / "learning" / "cases").mkdir(parents=True)
    (tmp_path / "knowledge" / "laws").mkdir(parents=True)
    case = tmp_path / "learning" / "cases" / "c.md"
    case.write_text("свидетель Петров, ПИНФЛ 31234567890123", "utf-8")
    law = tmp_path / "knowledge" / "laws" / "x.md"
    law.write_text("гражданин Петров", "utf-8")
    scrub_learning(tmp_path)
    assert "Петров" not in case.read_text("utf-8") and "Петров" in law.read_text("utf-8")


def test_laws_action():
    from src.transport.telegram_logic import laws_action
    assert laws_action("/laws", paused=False, running=False)[0] == "run"
    assert laws_action("/laws last", paused=True, running=True) == ("last", "")
    what, reply = laws_action("/laws", paused=True, running=False)
    assert what == "reply" and "Пауза" in reply
    what, reply = laws_action("/laws", paused=False, running=True)
    assert what == "reply" and "уже идёт" in reply
    assert laws_action("/laws apply", paused=False, running=False)[0] == "reply"  # перезагрузки из Telegram нет


def _answered(root, q, st, cfg, text, chat, answer="ответ", extra=None):
    """Вопрос и ответ целиком: очередь → запуск → outbox → work/done. Возвращает отправленное и задачу запуска."""
    handle_text(text, state=st, queue=q, cfg=cfg, chat_id=chat, extra=extra)
    seen, sent = [], []

    async def runner(tid):
        seen.append(json.loads((root / "work" / "queue" / f"{tid}.json").read_text("utf-8")))
        (root / "outbox").mkdir(exist_ok=True)
        (root / "outbox" / f"{tid}.md").write_text(answer, "utf-8")
        return RunResult(True, answer=answer)

    async def send(t, chat_id=None, **kw):
        sent.append((t, chat_id, kw))
    assert _run(process_one(root=root, queue=q, state=st, cfg=cfg, runner=runner, send=send)) == "done"
    return sent, seen[0]


def test_answer_replies_to_question_message(env):
    root, q, st, cfg = env
    sent, _ = _answered(root, q, st, cfg, "Какой штраф?", 5, answer="строка\n" * 1000, extra={"message_id": 42})
    assert len(sent) > 1
    assert sent[0][2] == {"reply_to": 42} and all(kw == {} for _, _, kw in sent[1:])


def test_previous_questions_of_same_chat_are_remembered(env):
    root, q, st, cfg = env
    cfg.max_auto_runs_per_day = 5
    _, first = _answered(root, q, st, cfg, "Какой штраф за скорость?", 5)
    assert first["context"] == []
    _answered(root, q, st, cfg, "Чужой вопрос", 6)
    q2 = Queue(root)  # как после перезапуска бота
    _, task = _answered(root, q2, st, cfg, "А если повторно?", 5)
    assert [c["question"] for c in task["context"]] == ["Какой штраф за скорость?"]
    assert (root / task["context"][0]["answer_file"]).exists()
    from src.core.llm.session_backend import build_prompt
    assert "context" in build_prompt("x") and "context" in build_prompt("x", "document")


def test_cloud_question_is_shown_in_chat_before_answer(env):
    root, q, st, cfg = env
    sent, _ = _answered(root, q, st, cfg, "/legal Какой штраф?", 5, extra={"cloud_id": 1})
    assert sent[0][0] == "📱 Вопрос из приложения:\nКакой штраф?" and sent[1][0] == "ответ"
