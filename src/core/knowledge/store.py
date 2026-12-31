"""База фрагментов законов: SQLite + FTS5 (LEGAL_AGENT_SPEC.md, раздел 4)."""
from __future__ import annotations

import sqlite3
from functools import lru_cache
from pathlib import Path

from .normalize import normalize

DEFAULT_DB = Path("knowledge/laws/laws.sqlite")

SCHEMA = """
CREATE TABLE IF NOT EXISTS fragments (
  id INTEGER PRIMARY KEY,
  code TEXT NOT NULL, act_id TEXT NOT NULL, article TEXT NOT NULL, part INTEGER NOT NULL,
  point TEXT DEFAULT '', article_title TEXT, chapter TEXT, text TEXT NOT NULL,
  language TEXT NOT NULL, edition_from TEXT, edition_to TEXT, status TEXT NOT NULL,
  unofficial_translation INTEGER DEFAULT 0, notes TEXT, source_url TEXT NOT NULL,
  elem_id TEXT, fetched_at TEXT NOT NULL, hash TEXT NOT NULL,
  UNIQUE(code, language, article, part, edition_from)
);
CREATE VIRTUAL TABLE IF NOT EXISTS fragments_fts USING fts5(norm, title_norm, tokenize='unicode61');
CREATE TABLE IF NOT EXISTS acts (
  code TEXT, language TEXT, act_id TEXT, title TEXT, source_url TEXT, fetched_at TEXT,
  raw_sha256 TEXT, future_changes TEXT, PRIMARY KEY(code, language, fetched_at)
);
-- Принятые, но ещё не вступившие редакции (23.12.2026): только статьи, которые в них отличаются от
-- действующего текста. kind: changed | new | repealed (part 0) | none (изменений нет, только отметка).
CREATE TABLE IF NOT EXISTS future_fragments (
  code TEXT NOT NULL, language TEXT NOT NULL, effective_from TEXT NOT NULL,
  article TEXT NOT NULL, part INTEGER NOT NULL, kind TEXT NOT NULL,
  article_title TEXT, text TEXT, source_url TEXT, fetched_at TEXT,
  PRIMARY KEY(code, language, effective_from, article, part)
);
-- Прежние редакции (28.12.2026): только выбранные статьи (sources.yaml, past_editions). Лежат отдельно, чтобы
-- обычный поиск не показывал отменённые ставки. edition: дата, на которую открыта редакция.
CREATE TABLE IF NOT EXISTS past_fragments (
  code TEXT NOT NULL, language TEXT NOT NULL, edition TEXT NOT NULL,
  article TEXT NOT NULL, part INTEGER NOT NULL,
  article_title TEXT, text TEXT, source_url TEXT, fetched_at TEXT,
  PRIMARY KEY(code, language, edition, article, part)
);
"""


def connect(db: Path = DEFAULT_DB) -> sqlite3.Connection:
    db.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(db)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    return con


def replace_act(con: sqlite3.Connection, code: str, language: str, frags: list[dict], act_meta: dict) -> int:
    """Новая загрузка акта: старая версия того же дня заменяется целиком (идемпотентно)."""
    ids = [r[0] for r in con.execute("SELECT id FROM fragments WHERE code=? AND language=?", (code, language))]
    if ids:
        con.executemany("DELETE FROM fragments_fts WHERE rowid=?", [(i,) for i in ids])
        con.execute("DELETE FROM fragments WHERE code=? AND language=?", (code, language))
    cols = ["code", "act_id", "article", "part", "article_title", "chapter", "text", "language",
            "edition_from", "edition_to", "status", "unofficial_translation", "notes", "source_url",
            "elem_id", "fetched_at", "hash"]
    for f in frags:
        cur = con.execute(f"INSERT INTO fragments({','.join(cols)}) VALUES({','.join('?' * len(cols))})",
                          [f.get(c, "") for c in cols])
        con.execute("INSERT INTO fragments_fts(rowid, norm, title_norm) VALUES(?,?,?)",
                    (cur.lastrowid, normalize(f["text"], language), normalize(f.get("article_title", ""), language)))
    con.execute("DELETE FROM future_fragments WHERE code=? AND language=?", (code, language))
    con.execute("INSERT OR REPLACE INTO acts VALUES(?,?,?,?,?,?,?,?)",
                (code, language, act_meta.get("act_id"), act_meta.get("title"), act_meta.get("source_url"),
                 act_meta.get("fetched_at"), act_meta.get("sha256"), act_meta.get("future_changes")))
    con.commit()
    return len(frags)


def loaded_acts(con: sqlite3.Connection) -> set[tuple[str, str]]:
    """Пары (код, язык), по которым в базе есть хотя бы один фрагмент."""
    return {(r[0], r[1]) for r in con.execute("SELECT DISTINCT code, language FROM fragments")}


def get_part(con, code: str, article: str, part: int | None = None, language: str = "ru"):
    q = "SELECT * FROM fragments WHERE code=? AND article=? AND language=?"
    args: list = [code, article, language]
    if part is not None:
        q += " AND part=?"
        args.append(part)
    return con.execute(q + " ORDER BY part", args).fetchall()


def _date_key(d: str) -> str:
    return d[6:10] + d[3:5] + d[:2]


def future_diff(current: list[dict], future: list[dict]) -> list[dict]:
    """Статьи будущей редакции, которые отличаются от действующих (по статье целиком: вставка части сдвигает
    номера следующих, поэтому сравнивать по частям нельзя)."""
    def by_art(frags):
        out: dict[str, list[dict]] = {}
        for f in frags:
            out.setdefault(f["article"], []).append(f)
        return out
    cur, fut = by_art(current), by_art(future)
    rows = []
    for art, parts in fut.items():
        if art not in cur:
            kind = "new"
        elif [p["text"] for p in parts] != [p["text"] for p in cur[art]]:
            kind = "changed"
        else:
            continue
        rows += [dict(article=art, part=p["part"], kind=kind, article_title=p.get("article_title", ""),
                      text=p["text"]) for p in parts]
    for art, parts in cur.items():
        if art not in fut:
            rows.append(dict(article=art, part=0, kind="repealed", article_title=parts[0].get("article_title", ""),
                             text="статья исключена"))
    return rows


def replace_future(con: sqlite3.Connection, code: str, language: str, effective_from: str, rows: list[dict],
                   source_url: str, fetched_at: str) -> None:
    con.execute("DELETE FROM future_fragments WHERE code=? AND language=? AND effective_from=?",
                (code, language, effective_from))
    rows = rows or [dict(article="", part=0, kind="none", article_title="", text="")]
    con.executemany("INSERT INTO future_fragments VALUES(?,?,?,?,?,?,?,?,?,?)",
                    [(code, language, effective_from, r["article"], r["part"], r["kind"], r["article_title"],
                      r["text"], source_url, fetched_at) for r in rows])
    con.commit()


def future_loaded(con: sqlite3.Connection) -> set[tuple[str, str, str]]:
    return {(r[0], r[1], r[2]) for r in con.execute(
        "SELECT DISTINCT code, language, effective_from FROM future_fragments")}


SCAN_EDITIONS = Path("knowledge/reference/scan_editions.yaml")


@lru_cache(maxsize=4)
def _scan_rows(path: Path, mtime: float) -> tuple[dict, ...]:
    import yaml
    out = []
    for law in yaml.safe_load(path.read_text("utf-8")) or []:
        for ed in law["editions"]:
            for p in ed["parts"]:
                out.append(dict(code=law["act"], language=law["language"], effective_from=ed["effective_from"],
                                article=str(p["article"]), part=p["part"], kind=p["kind"],
                                article_title=p.get("title", ""), text=p["text"], source_url=law["source_url"],
                                fetched_at=law["checked"], law=law["law"], scan=True))
    return tuple(out)


def scan_editions(code: str, article: str | None = None, path: Path = SCAN_EDITIONS) -> list[dict]:
    """Изменения, которые lex.uz опубликовал только сканом (31.12.2026): текст изменённых частей, узбекский."""
    if not path.exists():
        return []
    return [dict(r) for r in _scan_rows(path, path.stat().st_mtime)
            if r["code"] == code and (article is None or r["article"] == str(article))]


def get_future(con: sqlite3.Connection, code: str, article: str | None = None, language: str = "ru",
               part: int | None = None, effective_from: str | None = None) -> list[dict]:
    """Будущие редакции статьи (или всего акта), по возрастанию даты вступления."""
    q, args = "SELECT * FROM future_fragments WHERE code=? AND language=? AND kind!='none'", [code, language]
    if article is not None:
        q += " AND article=?"; args.append(article)
    if part is not None:
        q += " AND part=?"; args.append(part)
    if effective_from:
        q += " AND effective_from=?"; args.append(effective_from)
    rows = [dict(r, scan=False) for r in con.execute(q, args)]
    have = {(r["effective_from"], r["article"], r["part"]) for r in rows}
    rows += [r for r in scan_editions(code, article) if r["language"] == language
             and (part is None or r["part"] == part) and (not effective_from or r["effective_from"] == effective_from)
             and (r["effective_from"], r["article"], r["part"]) not in have]
    return sorted(rows, key=lambda r: (_date_key(r["effective_from"]), r["article"], r["part"]))


def replace_past(con: sqlite3.Connection, code: str, language: str, edition: str, rows: list[dict],
                 source_url: str, fetched_at: str) -> int:
    con.execute("DELETE FROM past_fragments WHERE code=? AND language=? AND edition=?", (code, language, edition))
    con.executemany("INSERT INTO past_fragments VALUES(?,?,?,?,?,?,?,?,?)",
                    [(code, language, edition, r["article"], r["part"], r.get("article_title", ""), r["text"],
                      source_url, fetched_at) for r in rows])
    con.commit()
    return len(rows)


def past_loaded(con: sqlite3.Connection) -> dict[tuple[str, str, str], set[str]]:
    """(код, язык, редакция) → загруженные статьи; отсутствующая в редакции статья отмечена частью 0."""
    out: dict[tuple[str, str, str], set[str]] = {}
    for c, l, e, a in con.execute("SELECT DISTINCT code, language, edition, article FROM past_fragments"):
        out.setdefault((c, l, e), set()).add(a)
    return out


def get_past(con: sqlite3.Connection, code: str, article: str | None = None, language: str = "ru",
             part: int | None = None, edition: str | None = None) -> list[sqlite3.Row]:
    """Прежние редакции выбранных статей, по возрастанию даты."""
    q, args = "SELECT * FROM past_fragments WHERE code=? AND language=? AND part>0", [code, language]
    for col, val in (("article", article), ("part", part), ("edition", edition)):
        if val is not None:
            q += f" AND {col}=?"; args.append(val)
    return sorted(con.execute(q, args), key=lambda r: (_date_key(r["edition"]), r["article"], r["part"]))
