"""Детерминированная проверка ответа (PLATFORM.md, раздел 11, шаг 1).

Формат ссылки в ответе: [КоАП ст. 289 ч. 2] или [KoAP 289:2] (en/uz: [KoAP art. 289 p. 2], [MJtK 289-modda 2-qism]).
Цитата: текст в «ёлочках» на той же строке, что и ссылка, должна дословно
(с точностью до пробелов и регистра) входить в текст процитированной части.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..knowledge.normalize import normalize_quote
from ..knowledge.store import get_part

CODE_ALIASES = {
    "коап": "KoAP", "koap": "KoAP", "mjtk": "KoAP", "мжтк": "KoAP",
    "ук": "UK", "упк": "UPK", "пдд": "PDD", "нк": "NK", "тк": "TK",
}
CITE_RE = re.compile(
    r"\[(?P<code>КоАП|KoAP|MJtK|МЖтК|УК|УПК|ПДД|НК|ТК)\s*"
    r"(?:ст\.|art\.)?\s*(?P<art>\d+(?:\^\d+)?)(?:-modda|-модда)?"
    r"(?:\s*(?:ч\.|p\.|:)\s*(?P<part>\d+)|\s*,?\s*(?P<part2>\d+)-(?:qism|қисм))?"
    r"(?P<lang>\s*\((?:ru|uz)\))?\]", re.I)
QUOTE_RE = re.compile(r"«([^»]{15,})»")


@dataclass
class CheckResult:
    citations: list[dict] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def check_answer(con, answer: str, *, quote_language: str = "ru") -> CheckResult:
    res = CheckResult()
    for ln, line in enumerate(answer.splitlines(), 1):
        cites = list(CITE_RE.finditer(line))
        parts_text: list[str] = []
        for m in cites:
            code = CODE_ALIASES[m.group("code").lower()]
            art = m.group("art")
            part = m.group("part") or m.group("part2")
            lang = (m.group("lang") or "").strip(" ()") or quote_language
            rows = get_part(con, code, art, int(part) if part else None, language=lang)
            entry = {"line": ln, "code": code, "article": art, "part": part, "language": lang, "found": bool(rows)}
            res.citations.append(entry)
            if not rows:
                res.errors.append(f"строка {ln}: нет в базе {code} ст. {art}" + (f" ч. {part}" if part else "") + f" ({lang})")
                continue
            for r in rows:
                parts_text.append(normalize_quote(r["text"]))
                if r["unofficial_translation"]:
                    res.warnings.append(f"строка {ln}: {code} ст. {art} ч. {r['part']} на русском это неофициальный перевод; официальный текст узбекский")
                if r["status"] != "действует":
                    res.errors.append(f"строка {ln}: {code} ст. {art} ч. {r['part']} имеет статус «{r['status']}»")
        for q in QUOTE_RE.finditer(line):
            nq = normalize_quote(q.group(1))
            if not cites:
                res.errors.append(f"строка {ln}: цитата без ссылки на статью: «{q.group(1)[:60]}…»")
                continue
            pieces = [p.strip(" .;,") for p in re.split(r"\s*(?:…|\.\.\.)\s*", nq) if p.strip(" .;,")]
            if not all(any(p in t for t in parts_text) for p in pieces):
                res.errors.append(f"строка {ln}: цитата не найдена в тексте указанной статьи: «{q.group(1)[:80]}»")
    if not res.citations:
        res.errors.append("в ответе нет ни одной ссылки на норму")
    return res
