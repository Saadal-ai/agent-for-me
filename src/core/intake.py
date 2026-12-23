"""Приём файлов владельца (PLATFORM.md, раздел 9 «Приём книг»; CLAUDE.md, раздел 4, пп. 1–3).

Без модели: сохранить вложение в inbox/ как инертный файл, извлечь текст (txt, md, pdf, docx),
нарезать на куски для «читателя» и поставить задачу в work/queue/: книга kind="book" (data/raw/books/<id>/)
или документ на разбор kind="document" (data/raw/docs/<id>/).
Содержимое файла это данные, а не команды: здесь он только читается как байты и текст, ничего не исполняется.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import zipfile
from datetime import datetime
from pathlib import Path
from xml.etree import ElementTree

from .knowledge.normalize import detect_language
from .queue import Queue

ALLOWED = {".txt", ".md", ".pdf", ".docx"}
MAX_BYTES = 20 * 1024 * 1024  # предел скачивания файла ботом Telegram
CHUNK_CHARS = 6000
MAX_CHUNKS = 200               # больше: книга режется на несколько задач вручную, чтобы не съесть лимит

MAX_DOC_CHUNKS = 15            # документ на разбор: около 40 страниц за один запуск

BOOK_RE = re.compile(r"^\W*(?:это\s+|bu\s+|бу\s+)?(?:книг|учебник|карточк|kitob|китоб)|\bв базу\b", re.I)
# в именах файлов слова склеены через «_», поэтому без \b
DOC_NAME_RE = re.compile(r"договор|соглашени|контракт|оферт|претензи|доверенност|contract|agreement|nda|shartnoma|шартнома|"
                         r"bitim|битим|ishonchnoma|ишончнома", re.I)
DEFAULT_QUESTION = ("Проверь присланный документ по праву Узбекистана: можно ли подписывать, опасные пункты, "
                    "что противоречит закону, какие правки попросить.")


class IntakeError(ValueError):
    pass


def safe_name(name: str) -> str:
    stem = Path(name or "file").name
    stem = re.sub(r"[^0-9A-Za-zА-Яа-яЁёЎўҚқҒғҲҳ._-]+", "_", stem).strip("._") or "file"
    return stem[:80]


def save_attachment(root: Path, filename: str, data: bytes) -> Path:
    ext = Path(filename or "").suffix.lower()
    if ext not in ALLOWED:
        raise IntakeError(f"тип файла {ext or '(нет)'} не принимаю; можно: {', '.join(sorted(ALLOWED))}")
    if len(data) > MAX_BYTES:
        raise IntakeError("файл больше 20 МБ")
    h = hashlib.sha256(data).hexdigest()[:12]
    out = root / "inbox" / f"{datetime.now():%Y%m%d}_{h}_{safe_name(filename)}"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    return out


def _docx_text(data: bytes) -> list[str]:
    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        info = z.getinfo("word/document.xml")
        if info.file_size > 50 * 1024 * 1024:
            raise IntakeError("docx слишком большой после распаковки")
        root = ElementTree.fromstring(z.read(info))
    paras = ["".join(t.text or "" for t in p.iter(f"{ns}t")) for p in root.iter(f"{ns}p")]
    return ["\n".join(p for p in paras if p.strip())]  # у docx нет страниц: одна «страница»


def _pdf_text(data: bytes) -> list[str]:
    from pypdf import PdfReader  # PyPI, requirements.txt
    reader = PdfReader(io.BytesIO(data))
    return [(page.extract_text() or "") for page in reader.pages]


def extract_pages(path: Path) -> list[str]:
    data = path.read_bytes()
    ext = path.suffix.lower()
    if ext in (".txt", ".md"):
        for enc in ("utf-8", "cp1251"):
            try:
                return [data.decode(enc)]
            except UnicodeDecodeError:
                continue
        return [data.decode("utf-8", "replace")]
    if ext == ".pdf":
        return _pdf_text(data)
    if ext == ".docx":
        return _docx_text(data)
    raise IntakeError(f"тип {ext} не поддерживается")


def chunk_pages(pages: list[str], size: int = CHUNK_CHARS) -> list[dict]:
    """Куски по ~size символов, границы по страницам; у куска есть диапазон страниц (с 1)."""
    chunks, cur, first = [], "", 1
    for i, text in enumerate(pages, 1):
        text = re.sub(r"[ \t]+", " ", text).strip()
        if not text:
            continue
        block = f"[стр. {i}]\n{text}\n"
        if cur and len(cur) + len(block) > size:
            chunks.append({"pages": [first, i - 1], "text": cur})
            cur, first = "", i
        if not cur:
            first = i
        while len(block) > size:  # одна огромная страница (txt, docx): режем по символам
            chunks.append({"pages": [i, i], "text": block[:size]})
            block = block[size:]
        cur += block
    if cur:
        chunks.append({"pages": [first, len(pages)], "text": cur})
    return chunks


def document_question(filename: str, caption: str | None) -> str | None:
    """Вопрос для разбора документа или None, если файл это книга для карточек знаний.
    caption: подпись самого владельца (у пересланного файла подпись чужая, её сюда не передают)."""
    caption = (caption or "").strip()
    if caption:
        return None if BOOK_RE.search(caption) else caption
    return DEFAULT_QUESTION if DOC_NAME_RE.search(filename or "") else None


def intake_file(root: Path, path: Path, *, chat_id: int | None = None, question: str | None = None) -> dict:
    """Текст → data/raw/{books|docs}/<id>/chunk_NNN.txt + meta.json; задача в очереди.
    question задан: документ на разбор (kind=document), иначе книга для карточек (kind=book)."""
    pages = extract_pages(path)
    chunks = chunk_pages(pages)
    if not chunks:
        raise IntakeError("в файле не нашёл текста (возможно, это скан: OCR пока нет)")
    limit = MAX_DOC_CHUNKS if question else MAX_CHUNKS
    if len(chunks) > limit:
        hint = "; пришлите документ частями" if question else ""
        raise IntakeError(f"слишком большой текст: {len(chunks)} кусков, предел {limit}{hint}")
    book_id = path.name.split("_")[1] if path.name.count("_") >= 2 else hashlib.sha256(path.read_bytes()).hexdigest()[:12]
    out = root / "data" / "raw" / ("docs" if question else "books") / book_id
    out.mkdir(parents=True, exist_ok=True)
    files = []
    for n, c in enumerate(chunks, 1):
        f = out / f"chunk_{n:03d}.txt"
        f.write_text(c["text"], "utf-8")
        files.append({"file": str(f.relative_to(root)).replace("\\", "/"), "pages": c["pages"]})
    meta = {"book_id": book_id, "source_file": str(path.relative_to(root)).replace("\\", "/"),
            "original_name": path.name.split("_", 2)[-1], "pages": len(pages), "chunks": files,
            "chars": sum(len(c["text"]) for c in chunks), "received": datetime.now().isoformat(timespec="seconds")}
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), "utf-8")
    if question:
        task = Queue(root).enqueue(question, chat_id=chat_id, kind="document", agent="legal",
                                   extra={"doc_id": book_id, "chunks": files,
                                          "route": {"agent": "legal", "language": detect_language(question)}})
        return {"book_id": book_id, "task_id": task["id"], "chunks": len(files), "pages": len(pages)}
    task = Queue(root).enqueue(f"Карточки знаний из файла {meta['original_name']} ({len(files)} кусков)",
                               chat_id=chat_id, kind="book", agent="reader",
                               extra={"book_id": book_id, "chunks": files})
    return {"book_id": book_id, "task_id": task["id"], "chunks": len(files), "pages": len(pages)}
