"""Справочник актов agents/legal/CODES.md: по теме или коду показывает, как называется акт и как на него ссылаться.

Раньше этот список лежал в скилле legal-answer, и агент читал его целиком на каждый вопрос.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

TABLE = Path(__file__).resolve().parents[3] / "agents/legal/CODES.md"
ROW_RE = re.compile(r"^- \*\*(?P<topic>.+?)\*\* \((?P<codes>[^)]+)\): (?P<text>.+)$")
MIN_PREFIX = 4   # короче общего начала не бывает: иначе «стаж» совпадёт со «старый»
MIN_SHARE = 0.4  # доля общего начала: «штрафстоянка» и «штрафы» это разные слова
TOPIC_WEIGHT = 3


@dataclass(frozen=True)
class Act:
    topic: str
    codes: tuple[str, ...]
    text: str

    def line(self) -> str:
        return f"{self.topic} ({', '.join(self.codes) or 'нет кода'}): {self.text}"


@lru_cache(maxsize=4)
def load(path: Path = TABLE) -> tuple[Act, ...]:
    acts = []
    for row in path.read_text("utf-8").splitlines():
        m = ROW_RE.match(row)
        if m:
            codes = () if m["codes"] == "нет кода" else tuple(c.strip() for c in m["codes"].split(","))
            acts.append(Act(m["topic"], codes, m["text"]))
    return tuple(acts)


def _words(s: str) -> list[str]:
    return re.findall(r"[0-9a-zа-яёқғҳў]+", s.lower().replace("ё", "е"))


def _likeness(a: str, b: str) -> float:
    """1.0 у одинаковых слов; у словоформ доля общего начала; у разных слов 0."""
    if a == b:
        return 1.0
    n = 0
    while n < min(len(a), len(b)) and a[n] == b[n]:
        n += 1
    share = n / max(len(a), len(b))
    return share if n >= MIN_PREFIX and share >= MIN_SHARE else 0.0


def find(query: str) -> list[Act]:
    """Строки справочника по коду, сокращению из ссылки или словам темы; совпадения в теме идут первыми."""
    from ..verifier.citations import CODE_ALIASES
    q = query.strip()
    code = CODE_ALIASES.get(q.lower(), q).upper()
    by_code = [a for a in load() if code in (c.upper() for c in a.codes)]
    if by_code:
        return by_code
    asked = {w for w in _words(q) if len(w) >= 3}
    scored = []
    for i, act in enumerate(load()):
        topic, text = _words(act.topic), _words(act.text)
        score = sum(max(TOPIC_WEIGHT * max((_likeness(w, t) for t in topic), default=0.0),
                        max((_likeness(w, t) for t in text), default=0.0)) for w in asked)
        if score:
            scored.append((-score, i, act))
    scored.sort(key=lambda x: x[:2])
    return [act for minus, _, act in scored if minus <= scored[0][0] / 2]  # слабее половины лучшего: случайные слова


def index() -> str:
    return "\n".join(f"{a.topic}: {', '.join(a.codes) or 'нет кода'}" for a in load())
