"""Архив документов: метки, поиск, выдача, копия в группе (Telegram заменён подменой)."""
import asyncio
import json
from types import SimpleNamespace as NS

import pytest

from src.core.docstore import DocStore, auto_tags, split_caption
from src.core.intake import IntakeError
from src.transport.docs_desk import DocsDesk

ME, GROUP = 5, -100


class FakeBot:
    def __init__(self, people=2):
        self.people, self.sent, self.captions, self.fail = people, [], [], None

    async def get_chat_member_count(self, chat_id):
        return self.people

    async def send_document(self, chat_id, source, caption=""):
        if self.fail:
            err, self.fail = self.fail, None
            raise err
        self.sent.append((chat_id, source, caption))
        return NS(message_id=len(self.sent), document=NS(file_id=f"file{len(self.sent)}"))

    async def edit_message_caption(self, *, chat_id, message_id, caption):
        self.captions.append((chat_id, message_id, caption))

    async def download(self, file_id, destination):
        destination.write("Договор аренды из группы".encode())


@pytest.fixture
def desk(tmp_path):
    saved = []
    d = DocsDesk(tmp_path, FakeBot(), save_group=saved.append, make_file=lambda path, name: path.name)
    d.saved = saved
    return d


def run(coro):
    return asyncio.run(coro)


def receive(desk, name, text="текст", caption=None, **kw):
    return run(desk.receive(name, text.encode(), caption_text=caption, chat_id=ME, **kw))


def queued(desk):
    return [json.loads(p.read_text("utf-8")) for p in (desk.root / "work/queue").glob("*.json")]


@pytest.mark.parametrize("name,caption,head,expected", [
    ("Договор_аренды_2026.pdf", "", "", ["договор", "аренда"]),
    ("scan1.pdf", "", "ПРОТОКОЛ об административном правонарушении. Штраф", ["протокол", "штраф"]),
    ("scan1.pdf", "", "Договор поставки. Претензия направляется в срок", ["договор"]),
    ("foto_1.jpg", "чек за ремонт", "", ["чек", "фото"]),
    ("ijara_shartnomasi.docx", "", "", ["договор", "аренда"]),
    ("обсуждение_контактов.txt", "", "", ["разное"]),
    ("факт.txt", "", "", ["разное"]),
])
def test_auto_tags(name, caption, head, expected):
    assert auto_tags(name, caption, head) == expected


@pytest.mark.parametrize("caption,expected", [
    ("проверь договор #Аренда", ("проверь договор", ["аренда"], False)),
    ("#важное #2026", ("", ["важное"], True)),
    ("в архив", ("в архив", [], True)),
    ("сохрани и проверь срок", ("сохрани и проверь срок", [], False)),
    (None, ("", [], False)),
])
def test_split_caption(caption, expected):
    assert split_caption(caption) == expected


def test_store_dedupes_and_survives_bad_names(tmp_path):
    st = DocStore(tmp_path)
    a, new = st.add("../../evil договор.pdf", b"1", tags=["Моя Метка"])
    assert new and st.path(a).parent == tmp_path / "documents" and st.path(a).read_bytes() == b"1"
    assert a["tags"] == ["моя_метка"]
    b, new = st.add("другое.pdf", b"1", tags=["важное"])
    assert not new and b["id"] == a["id"] and b["tags"] == ["моя_метка", "важное"]
    with pytest.raises(IntakeError):
        st.add("run.exe", b"2")
    st.index.write_text("{сломан", "utf-8")
    with pytest.raises(ValueError):
        st.add("c.pdf", b"3")
    assert st.index.read_text("utf-8") == "{сломан"


def test_note_has_no_personal_data(desk):
    receive(desk, "a.txt", caption="в архив, телефон +998 90 123 45 67")
    assert desk.store.get(1)["note"].startswith("телефон")
    assert "123 45 67" not in desk.store.index.read_text("utf-8")


def test_receive_routes(desk):
    assert "задача" in receive(desk, "Договор аренды.txt", "Договор аренды", "проверь #квартира")
    task = queued(desk)[0]
    assert task["kind"] == "document" and task["question"] == "проверь"
    assert desk.store.get(1)["tags"] == ["квартира", "договор", "аренда"]
    assert "Для разбора" in receive(desk, "протокол.txt", "б", None)          # вид известен: не книга
    assert "Для разбора" in receive(desk, "договор2.txt", "в", "в архив")
    assert "не читаю" in receive(desk, "foto.jpg", "г", "проверь")
    assert len(queued(desk)) == 1 and len(desk.store.all()) == 4
    receive(desk, "Право.txt", "д", "книга")
    assert {t["kind"] for t in queued(desk)} == {"document", "book"} and len(desk.store.all()) == 4
    assert not list((desk.root / "inbox").glob("head*"))


def test_broken_pdf_is_still_stored(desk):
    assert "не читается" in receive(desk, "договор.pdf", "не pdf", "проверь")
    assert len(desk.store.all()) == 1


def test_forwarded_caption_ignored(desk):
    receive(desk, "протокол.txt", caption="проверь #чужое", forwarded=True)
    assert "чужое" not in desk.store.get(1)["tags"] and not queued(desk)


def test_find_and_send(desk):
    receive(desk, "Договор аренды.txt", "а", "в архив")
    receive(desk, "чек.jpg", "б")
    text, docs = run(desk.command("/docs аренды", ME))
    assert [d["id"] for d in docs] == [1] and "№1" in text
    assert [d["id"] for d in run(desk.command("/docs чеки", ME))[1]] == [2]
    assert len(run(desk.command("/docs", ME))[1]) == 2
    assert run(desk.command("пришли мне договор аренды", ME)) == ("", [])
    assert run(desk.command("/doc №2", ME)) == ("", [])
    assert [s[:2] for s in desk.bot.sent] == [(ME, "0001_Договор_аренды.txt"), (ME, "0002_чек.jpg")]
    for question in ("меня остановил инспектор", "найди статью о разводе", "можно ли расторгнуть договор аренды", "/legal x", ""):
        assert run(desk.command(question, ME)) is None
    assert "нет" in run(desk.command("/doc 99", ME))[0]


def test_ask_archived_document(desk):
    receive(desk, "Договор аренды.txt", "Срок один год", "в архив")
    assert "задача" in run(desk.command("/doc 1 проверь срок", ME))[0]
    task = queued(desk)[0]
    assert task["question"] == "проверь срок" and task["kind"] == "document"
    assert "Срок один год" in (desk.root / task["chunks"][0]["file"]).read_text("utf-8")


def test_group_copy_tags_and_fetch_back(desk):
    receive(desk, "Договор аренды.txt", "а", "в архив")
    assert not desk.bot.sent
    assert "подключена" in run(desk.bind(GROUP, public=False)) and desk.saved == [GROUP]
    receive(desk, "чек.jpg", "б")
    run(desk.sync())
    assert [s[0] for s in desk.bot.sent] == [GROUP, GROUP] and "#аренда" in desk.bot.sent[0][2]
    run(desk.command("/tag 1 важное -аренда", ME))
    assert desk.store.get(1)["tags"] == ["договор", "важное"] and "#важное" in desk.bot.captions[0][2]
    desk.store.path(desk.store.get(1)).unlink()
    run(desk.command("/doc 1", ME))
    assert desk.bot.sent[-1][:2] == (ME, "file1")
    run(desk.command("/doc 1 проверь", ME))
    assert "из группы" in (desk.root / queued(desk)[0]["chunks"][0]["file"]).read_text("utf-8")
    run(desk.bind(GROUP, public=False, off=True))
    assert desk.group_id is None and desk.saved[-1] is None


def test_group_with_outsiders_gets_nothing(desk):
    receive(desk, "чек.jpg")
    assert "частной" in run(desk.bind(GROUP, public=True))
    desk.bot.people = 3
    assert "посторонние" in run(desk.bind(GROUP, public=False)) and desk.group_id is None
    desk.bot.people = 2
    run(desk.bind(GROUP, public=False))
    desk.bot.people = 3
    assert "посторонние" in receive(desk, "справка.jpg", "2")
    assert len(desk.bot.sent) == 1 and len(desk.store.all()) == 2


def test_group_failure_retries_and_migration(desk):
    receive(desk, "чек.jpg")
    desk.bot.fail = RuntimeError("сеть")
    assert "повторю" in run(desk.bind(GROUP, public=False))
    moved = RuntimeError("migrated")
    moved.migrate_to_chat_id = -200
    desk.bot.fail = moved
    assert run(desk.sync()) == "" and desk.group_id == -200 and desk.saved[-1] == -200
    assert desk.store.get(1)["tg"]["chat_id"] == -200


def test_background_claude_cannot_read_archive():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    deny = json.loads((root / ".claude/settings.auto.json").read_text("utf-8"))["permissions"]["deny"]
    assert "Read(./documents/**)" in deny
    assert "/documents/" in (root / ".gitignore").read_text("utf-8").splitlines()
