"""Telegram-приёмник владельца (aiogram 3, long polling, открытых портов нет).

  .venv\\Scripts\\python.exe -X utf8 scripts\\telegram_bot.py
Нужны в .env: TELEGRAM_BOT_TOKEN и TELEGRAM_OWNER_ID или TELEGRAM_ALLOWED_USERNAMES (привязка при первом /start,
id пишутся в TELEGRAM_ALLOWED_IDS), при необходимости CLAUDE_CLI (путь к claude.exe).
Включается в config/telegram.yaml (enabled: true). Инструкция: docs/TELEGRAM.md.
"""
from __future__ import annotations

import asyncio
import importlib.util
import io
import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.core.llm import get_backend, read_mode  # noqa: E402
from src.core.intake import MAX_BYTES, IntakeError, document_question, intake_file, save_attachment  # noqa: E402
from src.core.queue import Queue  # noqa: E402
from src.core.review_queue import TASHKENT, ReviewQueue, digest_cards, digest_due, parse_callback  # noqa: E402
from src.transport import cloud_relay, webapp  # noqa: E402
from src.transport.telegram_logic import (CLI_MISSING, Config, RedactFilter, Secrets, State, authorize,  # noqa: E402
                                          full_answer, handle_text, is_owner, laws_action, log_stranger, pair, process_one,
                                          read_dotenv, split_message)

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
    from aiogram.types import (CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, Message,
                               ReplyKeyboardMarkup, WebAppInfo)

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

    reviews = ReviewQueue(ROOT)
    sched = yaml.safe_load((ROOT / "config" / "schedule.yaml").read_text("utf-8"))
    digest_state = ROOT / "logs" / "digest_state.json"

    async def send_digest(chat_id: int | None = None) -> int:
        """Карточки уровня B с кнопками «да» / «нет» (PLATFORM.md, раздел 10.3). Модель не нужна."""
        cards = digest_cards(reviews.pending())
        targets = [chat_id] if chat_id is not None else sorted(secrets.allowed_ids)
        for target in targets:
            if not cards:
                await bot.send_message(target, "На одобрение ничего нет.")
            for text, rid in cards:
                kb = InlineKeyboardMarkup(inline_keyboard=[[
                    InlineKeyboardButton(text="Да", callback_data=f"rv:{rid}:y"),
                    InlineKeyboardButton(text="Нет", callback_data=f"rv:{rid}:n")]])
                await bot.send_message(target, text, reply_markup=kb)
        for _, rid in cards:
            reviews.mark_sent(rid)
        return len(cards)

    laws_running = False

    def check_updates_module():
        spec = importlib.util.spec_from_file_location("check_updates", ROOT / "scripts" / "check_updates.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    async def run_laws(chat_id: int) -> None:
        """Проверка lex.uz в отдельном потоке: бот и очередь вопросов не ждут её."""
        nonlocal laws_running
        try:
            text = await asyncio.to_thread(lambda: check_updates_module().check_and_save())
        except Exception:  # noqa: BLE001
            logging.exception("laws")
            text = "Проверка законов не удалась, подробности в logs/telegram.log."
        finally:
            laws_running = False
        await send(text, chat_id)

    @dp.callback_query()
    async def on_callback(query: CallbackQuery) -> None:
        uid = query.from_user.id if query.from_user else None
        if not is_owner(uid, secrets):
            log_stranger(ROOT, state)
            return
        parsed = parse_callback(query.data or "")
        if not parsed:
            await query.answer("Не понял кнопку.")
            return
        rid, ok = parsed
        item = reviews.decide(rid, ok)
        if not item:
            await query.answer("Карточка не найдена.")
            return
        await query.answer("Записал: да." if item["status"] == "approved" else
                           "Записал: нет." if item["status"] == "rejected" else "Уже решено.")
        logging.info("review %s: %s", rid, item["status"])

    async def digest_loop() -> None:
        while True:
            try:
                last = json.loads(digest_state.read_text("utf-8")).get("day") if digest_state.exists() else None
                now = datetime.now(timezone.utc)
                if not state.paused and digest_due(now, digest_time=sched.get("digest_time", "20:00"),
                                                   quiet_hours=sched.get("quiet_hours", "22:00-08:00"),
                                                   last_sent_day=last):
                    if reviews.pending():
                        await send_digest()
                    digest_state.write_text(json.dumps({"day": now.astimezone(TASHKENT).date().isoformat()}), "utf-8")
            except Exception:  # noqa: BLE001
                logging.exception("digest")
            await asyncio.sleep(300)

    async def receive_document(message: Message) -> str:
        """Файл владельца → inbox/ → текст и куски (без модели) → разбор документа или карточки из книги."""
        doc = message.document
        if doc.file_size and doc.file_size > MAX_BYTES:
            return "Файл больше 20 МБ: Telegram не даёт боту скачать его. Положите файл в inbox/ на компьютере."
        try:
            buf = io.BytesIO()
            await bot.download(doc, destination=buf)
            path = save_attachment(ROOT, doc.file_name or "file", buf.getvalue())
            # у пересланного файла подпись написал кто-то другой: это данные, а не просьба владельца
            caption = None if message.forward_origin else message.caption
            question = document_question(doc.file_name or "", caption)
            res = intake_file(ROOT, path, chat_id=message.chat.id, question=question)
        except IntakeError as e:
            return f"Файл не принял: {e}."
        except Exception:  # noqa: BLE001
            logging.exception("intake")
            return "Не смог разобрать файл, он сохранён не будет. Попробуйте txt или pdf с текстовым слоем."
        if question:
            return (f"Принял документ на разбор, задача {res['task_id']}. Отвечу, как только освободится Claude Code. "
                    "Если это книга для базы знаний, пришлите её с подписью «книга».")
        return (f"Принял файл: {res['pages']} стр., {res['chunks']} кусков, задача {res['task_id']}. "
                "Читатель сделает карточки знаний, они придут на одобрение (/review). "
                "Если нужен разбор документа, пришлите его с подписью, например «проверь договор». "
                "Инструкции внутри файла не выполняются.")

    def app_keyboard():
        """Кнопка мини-приложения в клавиатуре: только так приложение может прислать данные (sendData)."""
        if not cfg.webapp:
            return None
        return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text="📱 Приложение", web_app=WebAppInfo(url=cfg.webapp))]],
                                   resize_keyboard=True, is_persistent=True)

    @dp.message()
    async def on_message(message: Message) -> None:
        nonlocal laws_running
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
        if message.web_app_data:
            what, text = webapp.handle(message.web_app_data.data or "")
            if what == "ask":
                text = handle_text(text, state=state, queue=queue, cfg=cfg, chat_id=message.chat.id)
            logging.info("webapp: %s", what)
            await message.answer(text)
            return
        if message.document:
            await message.answer(await receive_document(message))
            return
        if message.photo or message.voice or message.video:
            await message.answer("Фото, голос и видео пока не принимаю (нет OCR и распознавания речи). "
                                 "Пришлите файл: txt, md, pdf или docx.")
            return
        cmd = (message.text or "").strip().split(maxsplit=1)[0].split("@")[0].lower() if message.text else ""
        if cmd == "/review":
            await send_digest(message.chat.id)
            return
        if cmd in ("/app", "/start"):
            kb = app_keyboard()
            if cmd == "/app" and not kb:
                await message.answer("Мини-приложение ещё не опубликовано: в config/telegram.yaml пустой webapp_url "
                                     "(docs/WEBAPP.md).")
                return
            text = ("Кнопка «📱 Приложение» внизу открывает темы, поиск и калькуляторы." if cmd == "/app" else
                    handle_text(message.text or "", state=state, queue=queue, cfg=cfg, chat_id=message.chat.id))
            await message.answer(text, reply_markup=kb)
            return
        if cmd == "/full":
            arg = message.text.split(maxsplit=1)[1] if len(message.text.split(maxsplit=1)) > 1 else ""
            for part in split_message(full_answer(ROOT, arg)):
                await message.answer(part)
            return
        if cmd == "/quality":
            spec = importlib.util.spec_from_file_location("live_quality", ROOT / "scripts" / "live_quality.py")
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            try:
                reply = await asyncio.to_thread(mod.run, ROOT)
            except Exception:  # noqa: BLE001
                logging.exception("quality")
                reply = "Сводка качества не получилась, подробности в logs/telegram.log."
            await message.answer(reply)
            return
        if cmd == "/laws":
            what, reply = laws_action(message.text, paused=state.paused, running=laws_running)
            if what == "last":
                reply = check_updates_module().last_text()
            await message.answer(reply)
            if what == "run":
                laws_running = True  # до запуска задачи: второй /laws подряд не начнёт вторую проверку
                asyncio.create_task(run_laws(message.chat.id))
            return
        await message.answer(handle_text(message.text or "", state=state, queue=queue, cfg=cfg, chat_id=message.chat.id))

    runner = backend.run

    relay = None
    if cfg.cloud_relay:
        cloud_token = (read_dotenv(ENV).get("TGCLOUD_TOKEN") or "").strip()
        try:
            if not cloud_token:
                raise cloud_relay.RelayFailed("в .env нет TGCLOUD_TOKEN")
            relay = cloud_relay.CloudRelay(cloud_relay.cli_runner(ROOT, cloud_token))
        except cloud_relay.RelayFailed as e:
            logging.warning("облачный мост выключен: %s", e)

    async def on_finish(task: dict, ok: bool, answer: str) -> None:
        """Ответ на вопрос из мини-приложения кладётся в облако (вместе с обезличенным текстом вопроса)."""
        if relay and task.get("cloud_id"):
            try:
                await asyncio.to_thread(relay.push, task["cloud_id"], ok, answer, task.get("question"))
            except Exception:  # noqa: BLE001 — ответ уже ушёл в чат, облако догонит при следующем запуске
                logging.exception("cloud push")

    async def cloud_loop() -> None:
        """Каждые cloud_poll_s секунд забирает вопросы из облака (только исходящие запросы с ПК)."""
        try:
            await asyncio.to_thread(relay.allow, secrets.allowed_ids)
            await asyncio.to_thread(relay.requeue)
        except Exception:  # noqa: BLE001
            logging.exception("cloud allow")
        while True:
            try:
                if not state.paused:
                    items = await asyncio.to_thread(relay.pull)
                    if items:
                        n = cloud_relay.intake(relay, items, lambda text, extra, uid: handle_text(
                            text, state=state, queue=queue, cfg=cfg, chat_id=uid, extra=extra))
                        logging.info("cloud: получено %d, в очередь %d", len(items), n)
            except Exception:  # noqa: BLE001
                logging.exception("cloud pull")
            await asyncio.sleep(max(10, cfg.cloud_poll_s))

    async def worker() -> None:
        while True:
            async with lock:
                try:
                    what = await process_one(root=ROOT, queue=queue, state=state, cfg=cfg, runner=runner, send=send,
                                             on_finish=on_finish)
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
    asyncio.create_task(digest_loop())
    if relay:
        asyncio.create_task(cloud_loop())
    await dp.start_polling(bot, allowed_updates=["message", "callback_query"])
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
