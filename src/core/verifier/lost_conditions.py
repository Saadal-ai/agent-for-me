"""Условия, которые есть в полном ответе, но пропали из короткой версии для Telegram.

Код не понимает смысла, поэтому это подсказка, а не ошибка: `check X.tg.md` показывает до
`LIMIT` мест полного ответа, где рядом с тем, о чём говорит короткая версия, стоит исключение,
второй путь или другая сумма, а в короткой их нет. Решает агент: вернуть условие или оставить.
Точнее работает раздел «Главные условия»: агент записывает их до сжатия, код ищет каждое в короткой.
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
# Раздел полного ответа, где агент сам записал условия, которые нельзя потерять
_KEY_HEAD_RE = re.compile(r"^#+\s*(?:Главные условия|Асосий шартлар|Asosiy shartlar)\s*$", re.I | re.M)
_KEY_NUM_RE = re.compile(r"\d+(?:[.,^]\d+)*")
# Текст самого документа (договор, письмо): его пунктам в короткой версии не место, подсказки по нему ложные
_DRAFT_RE = re.compile(r"^(#+)\s*(?:\S+\s+)?(?:Проекты?|Loyiha|Лойиҳа)(?![А-Яа-яЁёA-Za-z]).*?(?=^#{1,2}\s|^---|\Z)", re.I | re.M | re.S)
MIN_COVER = 0.4  # какая доля слов условия должна быть в двух соседних предложениях короткой


def _without_drafts(full: str) -> str:
    return _DRAFT_RE.sub("", full)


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
    for line in _without_drafts(full).split("\n---")[0].splitlines():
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
    units = _sentences(_without_drafts(full).split("\n---")[0])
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


def key_conditions(full: str) -> list[str] | None:
    """Пункты раздела «Главные условия»; None, если раздела нет."""
    m = _KEY_HEAD_RE.search(full)
    if not m:
        return None
    body = re.split(r"^(?:#|---)", full[m.end():], maxsplit=1, flags=re.M)[0]
    return [re.sub(r"\s+", " ", x).strip() for x in re.findall(r"^\s*(?:[-•*]|\d+[.)])\s+(.+)$", body, re.M)]


def _key_numbers(text: str) -> set[str]:
    text = re.sub(r"(?<=\d)[ \u00a0\u202f](?=\d{3}(?!\d))", "", _CITE_RE.sub(" ", text))
    return {n.replace(",", ".") for n in _KEY_NUM_RE.findall(text)}


def missing_key_conditions(short: str, full: str) -> list[str]:
    """Главные условия, которых в короткой нет: не хватает числа или большей части слов."""
    keys = key_conditions(full) or []
    lang = "uz" if detect_language(full) == "uz" else "ru"
    shorts = [_stems(s, lang) for s in _sentences(short)]
    windows = [a | b for a, b in zip(shorts, shorts[1:] + [set()])]
    numbers = _key_numbers(re.sub(r"(?m)^\s*\d+[.)]\s", " ", short))
    # частое слово ответа («ломбард», «долг») о пропаже условия не говорит: редкие весят больше
    units = [_stems(u, lang) for u in _sentences(full)]
    df = Counter(w for u in units for w in u)

    def weight(words: set[str]) -> float:
        return sum(math.log(1 + len(units) / df[w]) for w in words)

    out = []
    for key in keys:
        words = _stems(key, lang)
        cover = max((weight(words & w) / weight(words) for w in windows), default=0.0) if words else 1.0
        need = _key_numbers(key)
        lost = need - numbers
        # крупная сумма сама узнаёт условие, даже если остальное пересказано другими словами
        told = not lost and any(len(n) > 3 for n in need)
        if lost or (cover < MIN_COVER and not told):
            text = _CITE_RE.sub("", key).strip()
            out.append(text + (f" (нет числа {', '.join(sorted(lost))})" if lost else ""))
    return out
