"""Принятые, но ещё не вступившие редакции: сравнение по статьям и ссылки «ред. ДД.ММ.ГГГГ» (23.12.2026)."""
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.core.knowledge import store  # noqa: E402
from src.core.verifier.citations import check_answer  # noqa: E402


def _f(art, part, text, title="t"):
    return dict(article=art, part=part, text=text, article_title=title)


def test_future_diff_by_article():
    cur = [_f("1", 1, "a"), _f("1", 2, "b"), _f("2", 1, "c"), _f("3", 1, "d")]
    fut = [_f("1", 1, "a"), _f("1", 2, "b"), _f("2", 1, "c2"), _f("2", 2, "new part"), _f("2^1", 1, "e")]
    rows = store.future_diff(cur, fut)
    kinds = {(r["article"], r["kind"]) for r in rows}
    assert kinds == {("2", "changed"), ("2^1", "new"), ("3", "repealed")}
    assert [r["part"] for r in rows if r["article"] == "2"] == [1, 2]  # статья целиком, не только отличие


def test_future_citation_checked_against_future_text(tmp_path):
    con = store.connect(tmp_path / "t.sqlite")
    store.replace_act(con, "POZH", "ru", [dict(code="POZH", act_id="1", article="11", part=1, article_title="Права",
                                                chapter="", text="Граждане обязаны соблюдать требования.",
                                                language="ru", edition_from="2026-12-23", edition_to="",
                                                status="действует", unofficial_translation=0, notes="",
                                                source_url="u", elem_id="", fetched_at="f", hash="h")],
                      {"act_id": "1", "future_changes": "05.02.2027"})
    store.replace_future(con, "POZH", "ru", "05.02.2027",
                         [dict(article="11", part=1, kind="changed", article_title="Права",
                               text="Граждане обязаны не допускать повреждения систем противопожарной защиты.")],
                         "u?ONDATE=05.02.2027", "f")
    ok = check_answer(con, "С 05.02.2027: «не допускать повреждения систем противопожарной защиты» "
                           "[ЗПБ ст. 11 ч. 1 ред. 05.02.2027] [T1].")
    assert ok.ok, ok.errors
    bad = check_answer(con, "«не допускать повреждения систем противопожарной защиты» [ЗПБ ст. 11 ч. 1] [T1].")
    assert not bad.ok  # действующий текст другой
    missing = check_answer(con, "[ЗПБ ст. 11 ч. 2 ред. 05.02.2027]")
    assert not missing.ok
