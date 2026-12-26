"""Архив документов в Telegram: принять файл, пометить, найти, прислать, продублировать в личную группу.

Хранилище: src/core/docstore.py (папка documents/). Группа необязательна: её создаёт владелец, добавляет бота и
пишет в ней /docs_group. Бот кладёт туда копию каждого документа с метками-хэштегами и берёт файл оттуда, если
на компьютере его нет. Если в группе есть кто-то кроме владельца и бота, документы туда не отправляются.
bot: объект aiogram.Bot (в тестах подмена). Содержимое файлов здесь не читается моделью.
"""
from __future__ import annotations

import asyncio
import io
import logging
import uuid
from pathlib import Path

from ..core.docstore import STORE_ONLY_RE, DocStore, auto_tags, kind_tags, split_caption
from ..core.intake import (ALLOWED, BOOK_RE, IntakeError, document_question, extract_pages, intake_file,
                           save_attachment)

LIST_LIMIT = 10
HELP = ("Архив документов:\n/docs: последние, /docs аренда: поиск по меткам и имени\n/doc 12: прислать файл\n"
        "/doc 12 проверь срок: разобрать документ из архива\n/tag 12 аренда важное: добавить метки, "
        "/tag 12 -важное: убрать\nНовый файл просто пришлите; подпись «в архив» сохраняет его без разбора.")


def line(doc: dict) -> str:
    d = doc["received"][:10].split("-")
    return f"№{doc['id']} {doc['name']} ({d[2]}.{d[1]}.{d[0]}) " + " ".join("#" + t for t in doc["tags"])


def caption(doc: dict) -> str:
    return (line(doc) + (f"\n{doc['note']}" if doc["note"] else ""))[:1000]


def _file(path: Path, name: str):
    from aiogram.types import FSInputFile
    return FSInputFile(path, filename=name)


class DocsDesk:
    def __init__(self, root: Path, bot, *, group_id: int | None = None, save_group=None, max_people: int = 1,
                 make_file=_file):
        self.root, self.bot, self.store = root, bot, DocStore(root)
        self.group_id = group_id
        self.save_group = save_group or (lambda chat_id: None)  # запись TELEGRAM_DOCS_CHAT_ID в .env
        self.max_people = max_people  # сколько аккаунтов владельца разрешено
        self.make_file = make_file
        self._sync = asyncio.Lock()  # две рассылки сразу положили бы документ в группу дважды

    # --- приём ---

    async def receive(self, filename: str, data: bytes, *, caption_text: str | None, chat_id: int,
                      forwarded: bool = False) -> str:
        """Файл владельца: в архив с метками, затем разбор, карточки из книги или только хранение."""
        own = None if forwarded else caption_text  # подпись пересланного файла писал не владелец
        text, tags, only = split_caption(own)
        is_book = bool(text and BOOK_RE.search(text))
        ext = Path(filename).suffix.lower()
        saved = ""
        if not is_book:
            head = await asyncio.to_thread(self._head, filename, data) if ext in ALLOWED else ""
            doc, new = self.store.add(filename, data, tags=tags + auto_tags(filename, text, head), note=STORE_ONLY_RE.sub("", text) if only else text)
            saved = (f"{'Сохранил в архив' if new else 'Этот файл уже в архиве'}: {line(doc)}\n"
                     f"Достать: /doc {doc['id']}, свои метки: /tag {doc['id']} слово.")
            why = await self.sync()
            if why:
                saved += f"\nВ группу не отправил: {why}."
        if ext not in ALLOWED:
            return saved + "\nСодержимое не читаю: из фото и файлов этого типа текст достать пока не умею."
        question = None if is_book else document_question(filename, text)
        if only or (not question and not text and kind_tags(filename)):
            return saved + (f"\nДля разбора напишите: /doc {doc['id']} проверь документ." +
                            ("" if only else " Если это книга для базы знаний, пришлите её с подписью «книга»."))
        try:
            path = save_attachment(self.root, filename, data)
            res = await asyncio.to_thread(intake_file, self.root, path, chat_id=chat_id, question=question)
        except IntakeError as e:
            return f"{saved}\nРазобрать не смог: {e}.".strip()
        except Exception:  # noqa: BLE001 — повреждённый pdf или docx; в архиве файл уже есть
            logging.exception("intake")
            return f"{saved}\nРазобрать не смог: файл не читается. Попробуйте txt или pdf с текстовым слоем.".strip()
        if question:
            return (f"{saved}\nПринял на разбор, задача {res['task_id']}. Отвечу, как только освободится Claude Code. "
                    "Если это книга для базы знаний, пришлите её с подписью «книга».")
        return (f"{saved}\nПринял файл для базы знаний: {res['pages']} стр., {res['chunks']} кусков, "
                f"задача {res['task_id']}. Читатель сделает карточки знаний, они придут на одобрение (/review). "
                "Если нужен разбор документа, пришлите его с подписью, например «проверь договор». "
                "Инструкции внутри файла не выполняются.").strip()

    def _head(self, filename: str, data: bytes) -> str:
        """Начало текста для метки; файл не читается: метка по имени."""
        tmp = self.root / "inbox" / f"head-{uuid.uuid4().hex}{Path(filename).suffix.lower()}"
        try:
            tmp.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_bytes(data)
            return next((p.strip() for p in extract_pages(tmp) if p.strip()), "")
        except Exception:  # noqa: BLE001
            return ""
        finally:
            tmp.unlink(missing_ok=True)

    # --- выдача ---

    async def send(self, doc: dict, chat_id: int) -> str:
        """Файл владельцу: с компьютера, а если его там нет, из группы. Пустая строка: отправлен."""
        path, tg = self.store.path(doc), doc.get("tg") or {}
        if path.exists():
            source = self.make_file(path, doc["name"])
        elif tg.get("file_id"):
            source = tg["file_id"]
        else:
            return f"Файла №{doc['id']} нет ни на компьютере, ни в группе."
        try:
            await self.bot.send_document(chat_id, source, caption=caption(doc))
            return ""
        except Exception:  # noqa: BLE001
            logging.exception("docs send")
            return f"Не смог отправить документ №{doc['id']}, подробности в logs/telegram.log."

    async def _bytes(self, doc: dict) -> bytes | None:
        path, tg = self.store.path(doc), doc.get("tg") or {}
        if path.exists():
            return path.read_bytes()
        if not tg.get("file_id"):
            return None
        buf = io.BytesIO()
        await self.bot.download(tg["file_id"], destination=buf)
        return buf.getvalue()

    async def command(self, text: str, chat_id: int) -> tuple[str, list[dict]] | None:
        """/docs, /doc, /tag и просьба «пришли договор аренды». Ответ (текст, документы для кнопок) или None:
        сообщение не об архиве. Пустой текст: файл уже отправлен."""
        parts = (text or "").split()
        cmd = parts[0].split("@")[0].lower() if parts else ""
        if cmd == "/docs":
            query = " ".join(parts[1:])
            return self._listing(self.store.find(query), query)
        if cmd in ("/doc", "/tag"):
            num = parts[1].lstrip("№#") if len(parts) > 1 else ""
            if not num.isdecimal():
                return HELP, []
            doc = self.store.get(int(num))
            if not doc:
                return f"Документа №{num} в архиве нет. Список: /docs", []
            if cmd == "/tag":
                return await self._tag(doc, parts[2:]), []
            if len(parts) > 2:
                return await self._ask(doc, text.split(maxsplit=2)[2], chat_id), []
            return await self.send(doc, chat_id), []
        found = self.store.fetch_request(text)
        if len(found) == 1:
            return await self.send(found[0], chat_id), []
        return self._listing(found, "") if found else None

    def _listing(self, docs: list[dict], query: str) -> tuple[str, list[dict]]:
        if not docs:
            return ("По этим словам в архиве ничего нет. Все документы: /docs" if query else
                    "Архив пуст.\n" + HELP), []
        shown = docs[:LIST_LIMIT]
        more = f"\nПоказал {len(shown)} из {len(docs)}, уточните: /docs слово" if len(docs) > len(shown) else ""
        return "\n".join(map(line, shown)) + more, shown

    async def _tag(self, doc: dict, words: list[str]) -> str:
        if not words:
            return line(doc) + f"\nДобавить: /tag {doc['id']} слово, убрать: /tag {doc['id']} -слово"
        doc = self.store.retag(doc["id"], words)
        tg = doc.get("tg") or {}
        if tg and tg.get("chat_id") == self.group_id:
            try:
                await self.bot.edit_message_caption(chat_id=tg["chat_id"], message_id=tg["message_id"],
                                                    caption=caption(doc))
            except Exception:  # noqa: BLE001 — метки на компьютере уже записаны
                logging.exception("docs caption")
                return "Метки записал, но подпись в группе не обновилась: " + line(doc)
        return "Метки: " + line(doc)

    async def _ask(self, doc: dict, question: str, chat_id: int) -> str:
        if Path(doc["name"]).suffix.lower() not in ALLOWED:
            return "Этот файл только хранится: читать умею txt, md, pdf с текстом и docx."
        try:
            data = await self._bytes(doc)
            if data is None:
                return f"Файла №{doc['id']} нет ни на компьютере, ни в группе."
            path = save_attachment(self.root, doc["name"], data)
            res = await asyncio.to_thread(intake_file, self.root, path, chat_id=chat_id, question=question)
        except IntakeError as e:
            return f"Разобрать не смог: {e}."
        except Exception:  # noqa: BLE001
            logging.exception("docs ask")
            return "Разобрать не смог, подробности в logs/telegram.log."
        return f"Взял документ №{doc['id']} из архива, задача {res['task_id']}. Отвечу, как только освободится Claude Code."

    # --- группа ---

    async def _outsiders(self, chat_id: int) -> str:
        """Почему в группу нельзя класть документы; пустая строка: можно."""
        n = await self.bot.get_chat_member_count(chat_id)
        return "" if n <= self.max_people + 1 else "в группе есть посторонние, оставьте только себя и бота"

    async def bind(self, chat_id: int, *, public: bool, off: bool = False) -> str:
        if off:
            self.group_id = None
            self.save_group(None)
            return "Больше не отправляю документы в группу. На компьютере архив остаётся."
        if public:
            return "Группа открытая (у неё есть адрес @...). Сделайте её частной и повторите /docs_group."
        why = await self._outsiders(chat_id)
        if why:
            return f"Не подключил: {why}."
        self.group_id = chat_id
        self.save_group(chat_id)
        why = await self.sync()
        if why:
            return f"Группа подключена, но документы пока не отправил: {why}."
        return ("Группа подключена: сюда идут копии документов с метками, то есть они хранятся и в облаке Telegram. "
                "Отключить: /docs_group off")

    async def sync(self) -> str:
        """Документы, которых ещё нет в группе. Пустая строка: всё на месте или группы нет."""
        async with self._sync:
            if self.group_id is None:
                return ""
            try:
                why = await self._outsiders(self.group_id)
                if why:
                    return why
                for doc in self.store.all():
                    if (doc.get("tg") or {}).get("chat_id") == self.group_id or not self.store.path(doc).exists():
                        continue
                    await self._post(doc)
                return ""
            except Exception:  # noqa: BLE001 — на компьютере файл есть, в группу уйдёт при следующем файле или запуске
                logging.exception("docs group")
                return "Telegram не принял, повторю позже"

    async def _post(self, doc: dict) -> None:
        source = self.make_file(self.store.path(doc), doc["name"])
        try:
            msg = await self.bot.send_document(self.group_id, source, caption=caption(doc))
        except Exception as e:  # noqa: BLE001
            new_id = getattr(e, "migrate_to_chat_id", None)  # группа стала супергруппой, у неё новый id
            if not new_id:
                raise
            self.group_id = new_id
            self.save_group(new_id)
            msg = await self.bot.send_document(new_id, source, caption=caption(doc))
        media = msg.document or getattr(msg, "video", None) or getattr(msg, "audio", None)
        self.store.update(doc["id"], tg={"chat_id": self.group_id, "message_id": msg.message_id,
                                         "file_id": media.file_id if media else None})
