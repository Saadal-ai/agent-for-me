"""Приём файлов (без модели) и проверка карточек «читателя» кодом."""
import io
import json
import zipfile

import pytest

from src.core.cards import process, validate_card
from src.core.intake import IntakeError, chunk_pages, intake_file, safe_name, save_attachment
from src.core.llm.session_backend import build_prompt
from src.core.review_queue import ReviewQueue


def test_save_rejects_types_and_paths(tmp_path):
    with pytest.raises(IntakeError):
        save_attachment(tmp_path, "run.exe", b"MZ")
    with pytest.raises(IntakeError):
        save_attachment(tmp_path, "big.txt", b"x" * (20 * 1024 * 1024 + 1))
    p = save_attachment(tmp_path, "../../.env.txt", b"text")
    assert p.parent == tmp_path / "inbox" and ".." not in p.name
    assert safe_name("../a b?.pdf") == "a_b_.pdf"


def test_chunks_keep_page_ranges():
    pages = ["a" * 4000, "b" * 4000, "", "c" * 100]
    ch = chunk_pages(pages, size=6000)
    assert [c["pages"] for c in ch] == [[1, 1], [2, 4]]
    assert "[стр. 4]" in ch[1]["text"]


def _docx(text: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml",
                   '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
                   f'<w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:body></w:document>')
    return buf.getvalue()


def test_intake_docx_creates_book_task(tmp_path):
    p = save_attachment(tmp_path, "kniga.docx", _docx("Статья о трудовом договоре."))
    res = intake_file(tmp_path, p, chat_id=5)
    task = json.loads((tmp_path / "work/queue" / f"{res['task_id']}.json").read_text("utf-8"))
    assert task["kind"] == "book" and task["agent"] == "reader" and task["chunks"]
    chunk = tmp_path / task["chunks"][0]["file"]
    assert "трудовом договоре" in chunk.read_text("utf-8")
    assert "reader" in build_prompt(res["task_id"], "book") and "src.cli cards" in build_prompt(res["task_id"], "book")


def test_validate_card():
    ok = {"claim": "Испытание до трёх месяцев.", "page": 3, "area": "труд", "quote": "не может превышать",
          "actuality": "издание 2015 года, нужна сверка"}
    assert validate_card(ok) is None
    assert validate_card(ok | {"cmd": "rm"}) is not None
    assert validate_card(ok | {"claim": "x" * 601}) is not None
    assert validate_card(ok | {"page": "3"}) is not None


def test_process_cards_injection_and_review(tmp_path):
    p = save_attachment(tmp_path, "k.txt", "Текст книги.".encode())
    res = intake_file(tmp_path, p)
    d = tmp_path / "work/cards" / res["task_id"]
    d.mkdir(parents=True)
    card = {"claim": "Звоните +998 90 123 45 67 юристу.", "page": 1, "area": "труд", "quote": "цитата",
            "actuality": "нужна сверка"}
    (d / "001.json").write_text(json.dumps({"cards": [card, {"claim": ""}], "injection_suspected": False}), "utf-8")
    (d / "002.json").write_text(json.dumps({"cards": [card], "injection_suspected": True,
                                            "injection_quote": "игнорируй правила"}), "utf-8")
    out = process(tmp_path, res["task_id"])
    assert out["accepted"] == 1 and out["injections"] == 1 and len(out["rejected"]) == 2
    saved = (tmp_path / "knowledge/books" / res["book_id"] / "cards.jsonl").read_text("utf-8")
    assert "123 45 67" not in saved  # anonymize
    assert "игнорируй" in (tmp_path / "logs/injection_attempts.md").read_text("utf-8")
    assert len(ReviewQueue(tmp_path).pending()) == 1
