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
from src.core.intake import MAX_BYTES, IntakeError  # noqa: E402
from src.core.queue import Queue  # noqa: E402
from src.core.review_queue import TASHKENT, ReviewQueue, digest_cards, digest_due, parse_callback  # noqa: E402
from src.transport import cloud_relay, webapp  # noqa: E402
from src.transport.docs_desk import DocsDesk  # noqa: E402
from src.transport.telegram_logic import (CLI_MISSING, Config, RedactFilter, Secrets, State, authorize,  # noqa: E402
                                          full_answer, handle_text, is_owner, laws_action, log_stranger, pair, process_one,
                                          read_dotenv, split_message, update_dotenv)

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
                               ReplyKeyboardMarkup, ReplyParameters, WebAppInfo)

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

    async def send(text: str, chat_id: int | None = None, reply_to: int | None = None) -> None:
        """Ответ тому, кто спросил; без chat_id: всем привязанным аккаунтам. reply_to: сообщение с вопросом."""
        reply = ReplyParameters(message_id=reply_to, allow_sending_without_reply=True) if reply_to else None
        targets = [chat_id] if chat_id is not None else sorted(secrets.allowed_ids)
        for target in targets:
            for part in split_message(text):
                for attempt in range(3):  # обрыв сети не должен терять готовый ответ
                    try:
                        await bot.send_message(target, part, reply_parameters=reply)
                        break
                    except Exception:  # noqa: BLE001 — один недоступный чат не мешает другим
                        logging.exception("send, попытка %d", attempt + 1)
                        if attempt < 2:
                            await asyncio.sleep(5 * (attempt + 1))

    docs_chat = (read_dotenv(ENV).get("TELEGRAM_DOCS_CHAT_ID") or "").strip()
    desk = DocsDesk(ROOT, bot, group_id=int(docs_chat) if docs_chat.lstrip("-").isdecimal() else None,
                    save_group=lambda cid: update_dotenv(ENV, "TELEGRAM_DOCS_CHAT_ID", str(cid) if cid else ""),
                    max_people=max(1, len(secrets.allowed_ids)))

    async def docs_answer(message: Message, result) -> None:
        """Ответ архива; под списком кнопки, которые присылают файл."""
        text, docs = result
        if not text:
            return
        rows = [InlineKeyboardButton(text=f"№{d['id']}", callback_data=f"doc:{d['id']}") for d in docs]
        kb = InlineKeyboardMarkup(inline_keyboard=[rows[i:i + 5] for i in range(0, len(rows), 5)]) if rows else None
        parts = split_message(text)
        for part in parts[:-1]:
            await message.answer(part)
        await message.answer(parts[-1], reply_markup=kb)

    async def on_group(message: Message, uid: int | None) -> None:
        """В группе бот понимает только /docs_group от владельца; остальное не читает и не отвечает."""
        words = (message.text or "").split()
        if uid not in secrets.allowed_ids or not words or words[0].split("@")[0].lower() != "/docs_group":
            return
        off = len(words) > 1 and words[1].lower() == "off"
        try:
            desk.max_people = max(1, len(secrets.allowed_ids))
            reply = await desk.bind(message.chat.id, public=bool(message.chat.username), off=off)
        except Exception:  # noqa: BLE001
            logging.exception("docs_group")
            reply = "Не получилось подключить группу, подробности в logs/telegram.log."
        await message.answer(reply)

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
        if (query.data or "").startswith("doc:"):
            num = query.data[4:]
            doc = desk.store.get(int(num)) if num.isdecimal() else None
            await query.answer("" if doc else "Документа нет в архиве.")
            err = await desk.send(doc, uid) if doc else ""
            if err:
                await send(err, uid)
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
        """Файл или фото владельца → архив documents/ с метками → разбор документа или карточки из книги."""
        media = message.document or message.photo[-1]  # у фото последний размер самый большой
        name = (message.document.file_name or "file") if message.document else f"foto_{message.date:%Y-%m-%d}.jpg"
        if media.file_size and media.file_size > MAX_BYTES:
            return "Файл больше 20 МБ: Telegram не даёт боту скачать его, поэтому в архив он не попал."
        try:
            buf = io.BytesIO()
            await bot.download(media, destination=buf)
            # у пересланного файла подпись написал кто-то другой: это данные, а не просьба владельца
            return await desk.receive(name, buf.getvalue(), caption_text=message.caption, chat_id=message.chat.id,
                                      forwarded=bool(message.forward_origin))
        except IntakeError as e:
            return f"Файл не принял: {e}."
        except Exception:  # noqa: BLE001
            logging.exception("receive_document")
            return "Не смог принять файл, подробности в logs/telegram.log."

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
        if message.chat.type != "private" and uid in secrets.allowed_ids:
            await on_group(message, uid)
            return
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
                extra = {"source": "miniapp"}
                try:  # вопрос остаётся в чате обычным сообщением, ответ придёт на него
                    extra["message_id"] = (await message.answer(webapp.echo(text))).message_id
                except Exception:  # noqa: BLE001 — сбой показа не должен терять вопрос
                    logging.exception("webapp echo")
                text = handle_text(text, state=state, queue=queue, cfg=cfg, chat_id=message.chat.id, extra=extra)
            logging.info("webapp: %s", what)
            await message.answer(text)
            return
        if message.document or message.photo:
            await message.answer(await receive_document(message))
            return
        if message.voice or message.video:
            await message.answer("Голос и видео пока не принимаю. Пришлите документ или фото.")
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
        if cmd == "/docs_group":
            await message.answer(await desk.bind(0, public=False, off=True) if message.text.lower().endswith(" off") else
                                 "Создайте частную группу только для себя, добавьте туда этого бота и напишите в ней "
                                 "/docs_group. Копии документов будут храниться и там, то есть в облаке Telegram.")
            return
        try:
            found = await desk.command(message.text or "", message.chat.id)
        except Exception:  # noqa: BLE001 — сбой архива не должен терять вопрос
            logging.exception("docs")
            found = ("Архив документов не открылся, подробности в logs/telegram.log.", []) if cmd in (
                "/docs", "/doc", "/tag") else None
        if found is not None:
            await docs_answer(message, found)
            return
        await message.answer(handle_text(message.text or "", state=state, queue=queue, cfg=cfg, chat_id=message.chat.id,
                                         extra={"message_id": message.message_id}))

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
    asyncio.create_task(desk.sync())  # документы, не попавшие в группу в прошлый раз
    asyncio.create_task(digest_loop())
    if relay:
        asyncio.create_task(cloud_loop())
    await dp.start_polling(bot, allowed_updates=["message", "callback_query"])
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
