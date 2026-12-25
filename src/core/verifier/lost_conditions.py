"""Условия, которые есть в полном ответе, но пропали из короткой версии для Telegram.

Код не понимает смысла, поэтому это подсказка, а не ошибка: `check X.tg.md` показывает до
`LIMIT` мест полного ответа, где рядом с тем, о чём говорит короткая версия, стоит исключение,
второй путь или другая сумма, а в короткой их нет. Решает агент: вернуть условие или оставить.
"""
from __future__ import annotations

import math
import re
from collections import Counter

from ..knowledge.normalize import detect_language, normalize

LIMIT = 3
_CITE_RE = re.compile(r"\[[^\]\n]*\]")
_MARK_RE = re.compile(
    r"\bкроме\b|за исключением|\bисключени|если только|\bтолько (?:если|при|когда|по|для|в случа)|при отказе|"
    r"не распространя|не касается|не освобожда|не снима|не относится|друг(?:ой|ие|ого) (?:способ|пут|вариант)|"
    r"\bлибо\b|\bоднако\b|\bно (?:не|если|при|за|для|только)\b|"
    r"\bбундан мустасно|\bmustasno|\bфақат\b|\bfaqat\b|\bлекин\b|\blekin\b|\bаммо\b|\bammo\b|"
    r"татбиқ этилмайди|озод қилмайди|ozod qilmaydi", re.I)
_SENT_RE = re.compile(r"(?<=[.;!?])\s+(?=[«“\"(А-ЯЁЎҚҒҲA-Z])")
_SUM_RE = re.compile(r"\d{1,3}(?:[ \u00a0\u202f]\d{3})+")
_BRV_RE = re.compile(r"(?:БРВ|БҲМ|BHM)[^\d.;()]{0,12}\d{3} \d{3}(?! \d{3})", re.I)
_QUOTE_RE = re.compile(r"«[^»]*»")
_ART_RE = re.compile(r"\[([^\]\n]*?\b(?:ст\.\s*|п\.\s*)[\d^]+|[^\]\n]*?\b[\d^]+-(?:модда|modda|банд|band))", re.I)
MIN_SCORE = 5.0


def _stems(text: str, lang: str) -> set[str]:
    return {w for w in normalize(_CITE_RE.sub(" ", text), lang).split() if len(w) > 3 and not w.isdigit()}


def _sentences(text: str) -> list[str]:
    out = []
    for line in text.splitlines():
        line = re.sub(r"^\s*(?:[-•*]|\d+[.)])\s+", "", line).strip()
        if line and not line.startswith(("#", "---")):
            out += [s.strip() for s in _SENT_RE.split(line) if s.strip()]
    return out


def _sums(text: str) -> dict[str, str]:
    """Суммы текста: цифры → как написано. Размер самой БРВ («БРВ 440 000 сум») не сумма ответа."""
    return {re.sub(r"\D", "", m): m for m in _SUM_RE.findall(_BRV_RE.sub(" ", text))}


def lost_sums(short: str, full: str) -> list[str]:
    """По одной статье в полном ответе несколько сумм, а в короткой названа только часть из них."""
    have = set(_sums(short))
    by_article: dict[str, dict[str, str]] = {}
    for line in full.split("\n---")[0].splitlines():
        article = None
        for sent in _sentences(line):
            cites = _ART_RE.findall(sent)
            article = cites[-1].strip() if cites else article
            if article:
                by_article.setdefault(article, {}).update(_sums(sent))
    return [f"{art}: в короткой нет {', '.join(n for k, n in sums.items() if k not in have)}"
            for art, sums in by_article.items() if have & set(sums) and set(sums) - have][:LIMIT]


def lost_conditions(short: str, full: str, limit: int = LIMIT) -> list[str]:
    """Предложения полного ответа с условием, о котором короткая молчит, по убыванию важности."""
    lang = "uz" if detect_language(full) == "uz" else "ru"
    shorts = [_stems(s, lang) for s in _sentences(short)]
    seen = set().union(*shorts) if shorts else set()
    units = _sentences(full.split("\n---")[0])
    stems = [_stems(u, lang) for u in units]
    df = Counter(w for s in stems for w in s)

    def weight(words: set[str]) -> float:
        return sum(math.log(1 + len(units) / df[w]) for w in words if w in df)

    found = []
    for i, (unit, words) in enumerate(zip(units, stems)):
        if not words or not _MARK_RE.search(_QUOTE_RE.sub(" ", _CITE_RE.sub(" ", unit))):
            continue
        # «Другие способы: …» понятно только вместе с предыдущим предложением
        near = words | (stems[i - 1] if i else set())
        related = max((weight(near & s) for s in shorts), default=0.0)
        score = related * weight(words - seen) / weight(words)
        if score >= MIN_SCORE:
            found.append((score, re.sub(r"\s+", " ", _CITE_RE.sub("", unit)).strip()))
    found.sort(key=lambda x: -x[0])
    return [u for _, u in found[:limit]]
