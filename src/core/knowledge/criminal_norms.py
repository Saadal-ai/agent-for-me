"""Уголовная статья рядом со штрафом КоАП (слепая проверка 25.12.2026).

Об опасных уколах на дому бот назвал штраф и не назвал УК ст. 276^11. Во многих статьях КоАП второе такое же
нарушение или большой размер это уже преступление. Пары лежат в knowledge/reference/criminal_norms.yaml:
поиск показывает их рядом со статьёй КоАП, проверка ответа предупреждает, если УК не упомянут.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml

TABLE = Path(__file__).resolve().parents[3] / "knowledge/reference/criminal_norms.yaml"

REPEAT = "такое же нарушение после наказания по КоАП"
WHEN = {"repeat": REPEAT, "size": "", "other": "", "repeat_or_size": REPEAT + " или", "repeat_and_size": REPEAT + " и вместе с ним"}


@dataclass(frozen=True)
class CriminalNorm:
    koap: str
    parts: frozenset[int]  # части с описанием нарушения; пусто, если пара относится ко всей статье
    uk: str
    part: int
    when: str
    note: str
    topic: re.Pattern | None

    @property
    def condition(self) -> str:
        sep = "; " if self.when == "repeat" and self.note else " "
        return sep.join(x for x in (WHEN[self.when], self.note) if x)

    def covers(self, part: int | None) -> bool:
        """Часть КоАП из ссылки: само нарушение или санкция за него (следующая часть)."""
        return not self.parts or part is None or part in self.parts or part - 1 in self.parts


@lru_cache(maxsize=4)
def load(path: Path = TABLE) -> tuple[CriminalNorm, ...]:
    rows = yaml.safe_load(path.read_text("utf-8")) or []
    return tuple(CriminalNorm(r["koap"], frozenset(r.get("parts", [])), r["uk"], int(r["part"]), r["when"], r.get("note", ""),
                              re.compile(r["topic"], re.I) if "topic" in r else None) for r in rows)


def for_article(koap: str, part: int | None = None, text: str | None = None) -> list[CriminalNorm]:
    """Уголовные статьи рядом со статьёй КоАП. text: вопрос или ответ; без него пары с topic тоже возвращаются."""
    return [n for n in load() if n.koap == koap and n.covers(part)
            and (n.topic is None or text is None or n.topic.search(text))]


def missing_in_answer(answer: str, fines: set[tuple[str, int]], uk_articles: set[str]) -> list[str]:
    """Предупреждения: назван штраф КоАП (статья, часть с санкцией), а уголовной статьи рядом с ним нет.

    Достаточно назвать одну из уголовных статей пары: остальные агент видит в поиске.
    """
    out = []
    for koap in sorted({a for a, _ in fines}):
        near = {n for a, p in fines if a == koap for n in for_article(koap, p, answer)}
        if near and not {n.uk for n in near} & uk_articles:
            what = "; ".join(f"УК ст. {n.uk} ч. {n.part} ({n.condition})" for n in load() if n in near)
            out.append(f"рядом со штрафом КоАП ст. {koap} есть уголовная статья: {what}. Открой её и, если условие "
                       "возможно в этом деле, назови её вместе с условием")
    return out
