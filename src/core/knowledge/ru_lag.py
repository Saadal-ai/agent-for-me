"""Где русский текст lex.uz отстаёт от узбекского (официального).

23.12.2026: lex.uz сначала вносит поправки в узбекский текст, а в русский перевод позже (или не вносит).
Агент, который читает только русский текст, цитирует тогда старую норму. Признаки считаются из самой базы,
поэтому после перезагрузки акта предупреждение исчезает само:
  uz_only    статьи нет в русском тексте;
  ru_only    статьи нет в узбекском тексте (исключена или другой номер);
  more_parts в узбекском тексте статьи частей больше;
  acts       узбекская пометка называет поправку (с MIN_YEAR года), о которой русский текст акта не знает нигде.
Признак не доказывает расхождения по смыслу: он велит открыть узбекский текст и сверить.
Проверенные исключения: knowledge/reference/ru_lag.yaml.
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

import yaml

SKIP = Path("knowledge/reference/ru_lag.yaml")
MIN_YEAR = 2025  # более старые поправки в русских текстах есть, без пометки остались правки слов

_UZ_ACT_RE = re.compile(r"(20\d\d) йил \d+ \w+даги\s+(?:[А-ЯЎҚҒҲ]+-)?(\d+)-сонли")
_RU_ACT_RE = re.compile(r"№\s*(?:[А-ЯЁ]+-)?(\d+)(?![\d/])|\d\d/\d\d/(\d+)/\d+")  # «№ ЗРУ-1131», «03/25/1051/0278»


@lru_cache(maxsize=4)
def _skip(path: Path) -> dict:
    return (yaml.safe_load(path.read_text("utf-8")) or {}) if path.exists() else {}


def _known_in_ru(con, code: str) -> set[int]:
    rows = con.execute("SELECT notes FROM fragments WHERE code=? AND language='ru' AND notes<>''", (code,))
    return {int(a or b) for (n,) in rows for a, b in _RU_ACT_RE.findall(n)}


def ru_lag(con, code: str, article: str | None = None, path: Path = SKIP) -> dict[str, dict]:
    """{статья: {kind, ru, uz, acts, parts}} по акту (или одной статье). Акт только на одном языке: пусто."""
    skip = _skip(path)
    langs = {r[0] for r in con.execute("SELECT DISTINCT language FROM fragments WHERE code=?", (code,))}
    if not {"ru", "uz"} <= langs:
        return {}
    q, args = "SELECT article, language, part, notes FROM fragments WHERE code=? AND language IN ('ru','uz')", [code]
    if article is not None:
        q, args = q + " AND article=?", [code, str(article)]
    arts: dict[str, dict] = {}
    for art, lang, part, notes in con.execute(q + " ORDER BY id", args):
        a = arts.setdefault(art, {"ru": 0, "uz": 0, "found": {}})
        a[lang] += 1
        if lang == "uz":
            for year, num in _UZ_ACT_RE.findall(notes or ""):
                if int(year) >= MIN_YEAR:
                    a["found"].setdefault(int(num), []).append(str(part))
    known = _known_in_ru(con, code) if any(a["found"] for a in arts.values()) else set()
    ignore = {int(n) for k in ("*", code) for n in (skip.get("in_ru_already") or {}).get(k, [])}
    same = {str(x) for x in (skip.get("same_content") or {}).get(code, [])}
    out: dict[str, dict] = {}
    for art, a in arts.items():
        acts = {n: p for n, p in a["found"].items() if n not in known and n not in ignore}
        kind = ("uz_only" if not a["ru"] else "ru_only" if not a["uz"]
                else "more_parts" if a["uz"] > a["ru"] and art not in same else "acts" if acts else "")
        if kind:
            out[art] = {"kind": kind, "ru": a["ru"], "uz": a["uz"], "acts": sorted(acts),
                        "parts": list(dict.fromkeys(p for ps in acts.values() for p in ps))}
    return out


def describe(info: dict) -> str:
    """Одна фраза для агента: что не так с русским текстом статьи."""
    acts = ""
    if info["acts"]:
        acts = (" поправка № " + ", ".join(map(str, info["acts"]))
                + " (ч. " + ", ".join(info["parts"][:8]) + ") есть только в узбекском тексте;")
    head = {"uz_only": " статьи нет в русском тексте, она есть только в узбекском;",
            "ru_only": " в узбекском тексте этой статьи нет: возможно, она исключена, а русский текст старый;",
            "more_parts": f" в узбекском тексте частей {info['uz']}, в русском {info['ru']};",
            "acts": ""}[info["kind"]]
    return ("русский текст, возможно, отстал:" + head + acts).rstrip(";")
