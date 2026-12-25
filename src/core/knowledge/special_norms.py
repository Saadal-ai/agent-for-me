"""Особая статья КоАП вместо общей (слепая проверка 24.12.2026).

Таксисту без лицензии бот назвал общий штраф (ст. 165) вместо особого (ст. 176^3): ошибка больше чем вдвое.
Пары «дело → особая статья» лежат в knowledge/reference/special_norms.yaml. Поиск ставит особую статью в выдачу,
проверка ответа предупреждает, если названа только общая. Какая статья применяется, решает агент по её тексту.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml

TABLE = Path(__file__).resolve().parents[3] / "knowledge/reference/special_norms.yaml"

# В вопросе речь об ответственности или о праве что-то делать, а не просто упомянуто слово темы
NEED = (r"штраф|светит|накаж|протокол|изъял|забрал|отобрал|с проверк|мне (?:\w+ )?будет|bayonnoma|ushla|musodara|баённома|ушла|мусодара|"
        r"наказ|лиценз|разрешен|регистрац|уведомлен|незакон|легальн|поймал|грозит|ответственност|что будет|"
        r"litsenz|ruxsat|jarima|jazo|javobgar|nima bo.?l|noqonuniy|рухсат|жарима|жазо|жавобгар|нима бўл|ноқонуний")


# Сколько раз слова темы должны встретиться в ответе: одно упоминание (такси в ответе о туризме) ещё не тема
MIN_MENTIONS = 3


@dataclass(frozen=True)
class SpecialNorm:
    article: str
    part: int
    general: frozenset[str]
    what: str
    topic: re.Pattern
    need: re.Pattern


@lru_cache(maxsize=4)
def load(path: Path = TABLE) -> tuple[SpecialNorm, ...]:
    rows = yaml.safe_load(path.read_text("utf-8")) or []
    return tuple(SpecialNorm(r["article"], int(r["part"]), frozenset(r["general"]), r["what"],
                             re.compile(r["topic"], re.I), re.compile(r.get("need", NEED), re.I)) for r in rows)


def for_question(question: str) -> list[SpecialNorm]:
    """Особые статьи, которые надо показать на этот вопрос."""
    return [n for n in load() if n.topic.search(question) and n.need.search(question)]


def missing_in_answer(answer: str, koap_articles: set[str]) -> list[str]:
    """Предупреждения: в ответе есть общая статья, речь идёт о деле с особой статьёй, а она не названа."""
    return [f"КоАП ст. {', '.join(sorted(n.general & koap_articles))} это общая норма, а есть особая: "
            f"КоАП ст. {n.article} ({n.what}); открой её и проверь, не она ли применяется"
            for n in load() if n.general & koap_articles and n.article not in koap_articles
            and len(n.topic.findall(answer)) >= MIN_MENTIONS]
