"""База фрагментов законов: SQLite + FTS5 (LEGAL_AGENT_SPEC.md, раздел 4)."""
from __future__ import annotations

import sqlite3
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
