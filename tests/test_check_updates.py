import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]


def _load():
    sys.path.insert(0, str(ROOT / "scripts"))
    spec = importlib.util.spec_from_file_location("check_updates", ROOT / "scripts/check_updates.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _frag(article, part, text):
    return {"code": "X", "act_id": "1", "article": article, "part": part, "article_title": "", "chapter": "",
            "text": text, "language": "ru", "source_url": "u", "fetched_at": "t", "hash": ""}


def test_diff_finds_changed_added_removed(tmp_path):
    cu = _load()
    from src.core.knowledge import store
    con = store.connect(tmp_path / "t.sqlite")
    store.replace_act(con, "X", "ru", [_frag("1", 1, "а"), _frag("2", 1, "б"), _frag("3", 1, "в")],
                      {"act_id": "1", "title": "t", "source_url": "u", "fetched_at": "t", "future_changes": ""})
    new = [SimpleNamespace(article="1", text="а"), SimpleNamespace(article="2", text="б изменено"),
           SimpleNamespace(article="4", text="г")]
    d = cu.diff_act(con, "X", "ru", new)
    assert d == {"changed": ["2"], "added": ["4"], "removed": ["3"], "was_empty": False}


def test_pending_detected_when_quote_appears():
    cu = _load()
    from src.core.knowledge.normalize import normalize
    pend = [{"act": "NK", "law": "ЗРУ-1205", "changes": [{"article": "110", "quote_uz": "пеня тўланмаган солиқ суммасидан ошиб кетиши мумкин эмас"}]}]
    assert cu.pending_status(pend, {("NK", "uz"): normalize("старый текст", "uz")}) == []
    body = normalize("... Бунда пеня тўланмаган солиқ суммасидан ошиб кетиши мумкин эмас.", "uz")
    assert len(cu.pending_status(pend, {("NK", "uz"): body})) == 1


def test_short_text():
    cu = _load()
    assert "изменений в законах базы нет" in cu.short_text({"changed": [], "errors": [], "future": [], "pending_done": []})
    assert "NK_ru" in cu.short_text({"changed": ["NK_ru"], "errors": [], "future": [], "pending_done": []})


def test_save_and_last_text(tmp_path):
    cu = _load()
    assert "ещё не было" in cu.last_text(tmp_path)
    summary = {"changed": ["NK_ru"], "errors": [], "future": [], "pending_done": []}
    out = cu.save_report("# отчёт\n", summary, tmp_path)
    assert out.exists()
    text = cu.last_text(tmp_path)
    assert "Последняя проверка" in text and "NK_ru" in text


def test_check_and_save_no_apply(tmp_path, monkeypatch):
    cu = _load()
    seen = {}

    def fake_run(codes, *, from_raw, apply, root):
        seen.update(from_raw=from_raw, apply=apply)
        return "# r\n", {"changed": ["SK_uz"], "errors": [], "future": [], "pending_done": []}

    monkeypatch.setattr(cu, "run", fake_run)
    text = cu.check_and_save(reports=tmp_path)
    assert seen == {"from_raw": False, "apply": False}  # из Telegram база не меняется
    assert "SK_uz" in text and "--apply" in text
    assert (tmp_path / "last.json").exists()


def test_changed_parts_catch_shift_and_answers_are_listed(tmp_path):
    cu = _load()
    from src.core.knowledge import store
    con = store.connect(tmp_path / "t.sqlite")
    store.replace_act(con, "UK", "ru", [dict(_frag(*x), code="UK") for x in (("5", 1, "а"), ("5", 2, "б"), ("6", 1, "в"))],
                      {"act_id": "1", "title": "t", "source_url": "u", "fetched_at": "t", "future_changes": ""})
    new = [SimpleNamespace(article="5", part=1, text="а"), SimpleNamespace(article="5", part=2, text="новая"),
           SimpleNamespace(article="5", part=3, text="б"), SimpleNamespace(article="6", part=1, text="в")]
    parts = cu.changed_parts(con, "UK", "ru", new)
    assert parts == {("UK", "ru", "5", "2"), ("UK", "ru", "5", "")}  # вставка сдвинула часть 2
    (tmp_path / "outbox").mkdir()
    (tmp_path / "outbox/a.ru.md").write_text("Текст [УК ст. 5 ч. 2].", "utf-8")
    (tmp_path / "outbox/b.ru.md").write_text("Текст [УК ст. 5 ч. 1], [УК ст. 6 ч. 1].", "utf-8")
    assert cu.affected_answers(con, parts, tmp_path) == ["outbox/a.ru.md: UK 5 ч. 2"]


def test_apply_reloads_future_editions(tmp_path, monkeypatch):
    cu = _load()
    from src.core.knowledge import store
    con = store.connect(tmp_path / "t.sqlite")
    seen = []
    monkeypatch.setattr(cu, "RAW", tmp_path)
    monkeypatch.setattr(cu, "export_markdown", lambda *a: None)
    monkeypatch.setattr(cu, "load_future", lambda con, act, lang, frags, dates: seen.append(dates))
    frag = SimpleNamespace(to_dict=lambda: _frag("1", 1, "а"))
    meta = {"act_id": "1", "title": "t", "source_url": "u", "fetched_at": "t", "future_changes": "05.02.2027,01.01.2028"}
    cu._apply(con, {"code": "X"}, "ru", [frag], meta, tmp_path)
    assert seen == [["05.02.2027", "01.01.2028"]]


def test_drug_law_is_current_edition():
    """2229 на lex.uz это редакция до 2016 года, там о рознице говорит ст. 13."""
    import pytest
    from src.core.knowledge import store
    db = ROOT / store.DEFAULT_DB
    if not db.exists():
        pytest.skip("нет базы законов")
    rows = store.get_part(store.connect(db), "LEK", "20", 1)
    if not rows:
        pytest.skip("LEK не загружен")
    assert "только аптеками" in rows[0]["text"]


def test_construction_fine_before_and_after_permit():
    """До 30.12.2026 штраф за стройку без уведомления, после: без разрешения; сумма одна."""
    import pytest
    from src.core.knowledge import store
    db = ROOT / store.DEFAULT_DB
    if not db.exists():
        pytest.skip("нет базы законов")
    con = store.connect(db)
    old = store.get_past(con, "KoAP", "99", language="ru", part=17, edition="11.12.2026")
    if not old:
        pytest.skip("прежняя редакция не загружена")
    assert "без уведомления" in old[0]["text"]
    assert "без разрешения" in store.get_part(con, "KoAP", "99", 17)[0]["text"]
    assert "ста пятидесяти" in store.get_past(con, "KoAP", "99", language="ru", part=18, edition="11.12.2026")[0]["text"]


def test_fee_citations_point_to_a_rate_not_to_a_heading():
    """Строка 1 приложения о госпошлине теперь заголовок: ставка в ответе должна ссылаться на свою строку."""
    import re
    bad = re.compile(r"\[(?:ЗГП прил\. 1 ч\. 1|DBTQ (?:1-ilova|ilova 1,?|ilova 1-modda) 1-qism|ДБТҚ (?:илова 1|прил\. 1) (?:ч\. 1|1-қисм))(?: \(uz\))?\]")
    found = [p.name for p in (ROOT / "outbox").rglob("*.md") if bad.search(p.read_text(encoding="utf-8"))]
    assert found == []
