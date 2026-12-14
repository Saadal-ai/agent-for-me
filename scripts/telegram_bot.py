"""Telegram-приёмник владельца (aiogram 3, long polling, открытых портов нет).

  .venv\\Scripts\\python.exe -X utf8 scripts\\telegram_bot.py
Нужны в .env: TELEGRAM_BOT_TOKEN и TELEGRAM_OWNER_ID или TELEGRAM_ALLOWED_USERNAMES (привязка при первом /start,
id пишутся в TELEGRAM_ALLOWED_IDS), при необходимости CLAUDE_CLI (путь к claude.exe).
Включается в config/telegram.yaml (enabled: true). Инструкция: docs/TELEGRAM.md.
"""
from __future__ import annotations

import asyncio
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.core.llm import get_backend, read_mode  # noqa: E402
from src.core.queue import Queue  # noqa: E402
from src.transport.telegram_logic import (CLI_MISSING, Config, RedactFilter, Secrets, State, authorize,  # noqa: E402
                                          handle_text, log_stranger, pair, process_one, read_dotenv,
                                          split_message)

LOG = ROOT / "logs" / "telegram.log"
ENV = ROOT / ".env"


def setup_logging(token: str) -> None:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    handler = logging.FileHandler(LOG, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    handler.addFilter(RedactFilter(token))
    logging.basicConfig(level=logging.INFO, handlers=[handler])


async def main() -> int:
    cfg = Config.load(ROOT / "config" / "telegram.yaml")
    if not cfg.enabled:
        print("Telegram выключен: config/telegram.yaml, enabled: false")
        return 1
    try:
        secrets = Secrets.from_env(read_dotenv(ENV))
    except ValueError as e:
        print(e)
        return 1
    setup_logging(secrets.token)

    from aiogram import Bot, Dispatcher
    from aiogram.types import Message

    bot = Bot(secrets.token)
    dp = Dispatcher()
    queue = Queue(ROOT)
    state = State(ROOT)
    # все вызовы модели только через core/llm: режим из config/mode.yaml (A: claude -p, B: API)
    mode = read_mode(ROOT)
    backend = get_backend(ROOT, mode, claude_bin=secrets.claude_bin, timeout_s=cfg.run_timeout_min * 60,
                          max_turns=cfg.max_turns)

    def refresh_backend() -> None:
        if hasattr(backend, "refresh"):
            backend.refresh()
        ok, why = backend.available()
        state.cli_path = backend.name if ok else None
        logging.info("бэкенд %s: %s", backend.name, why)

    refresh_backend()
    lock = asyncio.Lock()  # один запуск Claude Code за раз

    async def send(text: str, chat_id: int | None = None) -> None:
        """Ответ тому, кто спросил; без chat_id: всем привязанным аккаунтам."""
        targets = [chat_id] if chat_id is not None else sorted(secrets.allowed_ids)
        for target in targets:
            for part in split_message(text):
                try:
                    await bot.send_message(target, part)
                except Exception:  # noqa: BLE001 — один недоступный чат не мешает другим
                    logging.exception("send")

    @dp.message()
    async def on_message(message: Message) -> None:
        uid = message.from_user.id if message.from_user else None
        uname = message.from_user.username if message.from_user else None
        who = authorize(secrets, user_id=uid, username=uname, chat_id=message.chat.id, text=message.text or "")
        if who == "stranger":
            log_stranger(ROOT, state)  # чужим не отвечаем
            return
        if who == "pair":
            pair(secrets, user_id=uid, username=uname, env_path=ENV)
            logging.info("привязан разрешённый аккаунт (%d из %d)", len(secrets.paired), len(secrets.allowed_usernames))
            await message.answer("Аккаунт привязан. Теперь можно задавать вопросы: просто текстом или /legal <вопрос>.")
        if message.document or message.photo or message.voice or message.video:
            await message.answer("Вложения пока не принимаю: они пойдут через inbox и читателя (этап L5).")
            return
        await message.answer(handle_text(message.text or "", state=state, queue=queue, cfg=cfg, chat_id=message.chat.id))

    runner = backend.run

    async def worker() -> None:
        while True:
            async with lock:
                try:
                    what = await process_one(root=ROOT, queue=queue, state=state, cfg=cfg, runner=runner, send=send)
                except Exception:  # noqa: BLE001 — обработчик не должен умирать
                    logging.exception("worker")
                    what = "error"
            logging.info("worker: %s", what)
            if what == "no_cli":  # CLI могли поставить без перезапуска бота
                refresh_backend()
            await asyncio.sleep(cfg.pause_between_runs_s if what in ("done", "retry", "failed", "error") else 10)

    try:
        await send("Бот запущен. Если вы писали, пока компьютер был выключен, и не получили ответа, повторите вопрос.")
        if not state.cli_path:
            await send(CLI_MISSING.format(cli=secrets.claude_bin) if mode == "claude_code_only"
                       else backend.available()[1])
    except Exception:  # noqa: BLE001
        logging.exception("startup message")
    asyncio.create_task(worker())
    await dp.start_polling(bot, allowed_updates=["message"])
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
