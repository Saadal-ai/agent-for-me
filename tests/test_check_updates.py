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
