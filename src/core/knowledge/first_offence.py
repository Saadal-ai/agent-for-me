"""Освобождение для нарушившего впервые: КоАП и УК прощают, если человек сам устранил нарушение или возместил ущерб.

В слепой проверке 28.12.2026 три ответа из восьми назвали штраф и не сказали об этом. Код ищет такую часть
в самой статье и напоминает о ней; подходит ли она к случаю, решает агент по тексту части.
"""
from __future__ import annotations

import re

from . import store

_CODES = {"KoAP": "КоАП", "UK": "УК"}
_EXEMPT_RE = re.compile(r"впервые совершивш\w+.*освобождается от", re.S)
_SAID_RE = re.compile(r"впервые|первое нарушени|(?:в )?перв(?:ый|ом|ого) (?:раз|случа|нарушен)\w*|(?:биринчи|birinchi) (?:марта|маротаба|бор|marta|marotaba|bor)", re.I)


def exemption(con, code: str, article: str) -> tuple[int, str] | None:
    """(часть, текст) об освобождении впервые нарушившего или None."""
    if code not in _CODES:
        return None
    for r in store.get_part(con, code, article):
        if _EXEMPT_RE.search(r["text"]):
            return r["part"], r["text"]
    return None


def missing_in_answer(con, answer: str, cited: list[tuple[str, str, int | None]]) -> list[str]:
    """Предупреждения о статьях с таким освобождением, о котором в ответе ни слова."""
    if _SAID_RE.search(answer):
        return []
    out = []
    for code, article in dict.fromkeys((c, a) for c, a, _ in cited):
        found = exemption(con, code, article)
        if found and not any(c == code and a == article and str(p) == str(found[0]) for c, a, p in cited):
            out.append(f"{_CODES[code]} ст. {article}: нарушившего впервые могут освободить (ч. {found[0]}). Если ответ пугает "
                       f"этим наказанием, скажите об условии: «{found[1][:260]}»")
    return out
