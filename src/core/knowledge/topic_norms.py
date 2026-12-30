"""Главные нормы бытовых тем: вопрос «милиция не берёт заявление» → ОВД ст. 16, УПК ст. 329 и другие.

Слова таких вопросов с текстом закона не совпадают, и поиск нужную норму не находит. Таблица лежит
в knowledge/reference/topic_norms.yaml; поиск ставит эти нормы в начало выдачи.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml

from src.core.knowledge.normalize import APOSTROPHES, detect_language, uz_cyr_to_lat

# показываем узбекский текст: русского на lex.uz нет, а в SHKOLA (Положение о школе) он отстал (п. 42 о сертификате)
<<<<<<< HEAD
UZ_ONLY = frozenset({"MPOT", "SHNG", "DETPOS", "NTEK", "ARIJ", "AVIAP", "BPOT", "BNORM", "MPLAT", "PROP", "PODV", "STOYT", "SHKOLA", "KM244", "POCHT"})
=======
UZ_ONLY = frozenset({"DETPOS", "NTEK", "ARIJ", "AVIAP", "BPOT", "BNORM", "MPLAT", "PROP", "PODV", "STOYT", "SHKOLA", "KM244", "POCHT"})
>>>>>>> 18a37d3e92ecdb4cb91a943e7f7ff3b533595655
MENU_MIN_WORDS = 6
TABLE = Path(__file__).resolve().parents[3] / "knowledge/reference/topic_norms.yaml"


@dataclass(frozen=True)
class Topic:
    what: str
    topic: re.Pattern
    need: re.Pattern | None
    exclude: re.Pattern | None
    norms: tuple[tuple[str, str, int], ...]
    has: str
    # другие способы сказать то же: вариант подходит, когда в вопросе нашлись все его части
    also: tuple[tuple[re.Pattern, ...], ...] = ()
    # то же для узбекских вопросов: ищется в тексте после fold_uz, поэтому одно выражение ловит обе графики
    uz: tuple[re.Pattern, ...] = ()
    uz_not: re.Pattern | None = None

    def matches(self, question: str) -> bool:
        if self.exclude and self.exclude.search(question):
            return False
        main = self.topic.search(question) and (not self.need or self.need.search(question))
        return (bool(main) or any(all(part.search(question) for part in variant) for variant in self.also)
                or self._matches_uz(question))

    def _matches_uz(self, question: str) -> bool:
        if not self.uz or detect_language(question) != "uz":
            return False
        text = fold_uz(question)
        return all(part.search(text) for part in self.uz) and not (self.uz_not and self.uz_not.search(text))


def fold_uz(text: str) -> str:
    """Узбекский вопрос в латинице без апострофов: «рўйхат», «ro‘yxat» и «royxat» дают одно «royxat»."""
    return "".join(ch for ch in uz_cyr_to_lat(text) if ch not in APOSTROPHES)


def _rx(pattern: str | None) -> re.Pattern | None:
    return re.compile(pattern, re.I) if pattern else None


@lru_cache(maxsize=4)
def load(path: Path = TABLE) -> tuple[Topic, ...]:
    rows = yaml.safe_load(path.read_text("utf-8")) or []
    return tuple(Topic(r["what"], re.compile(r["topic"], re.I), _rx(r.get("need")), _rx(r.get("not")),
                       tuple((c, str(a), int(p)) for c, a, p in r["norms"]), r["has"],
                       tuple(tuple(re.compile(x, re.I) for x in v) for v in r.get("also", ())),
                       tuple(re.compile(x) for x in r.get("uz", ())), _rx(r.get("uz_not"))) for r in rows)


def for_question(question: str) -> list[tuple[str, str, int]]:
    """Нормы (код, статья, часть), которые надо показать первыми; без повторов, в порядке таблицы."""
    return list(dict.fromkeys(n for t in load() if t.matches(question) for n in t.norms))


def menu(question: str) -> str:
    """Список тем к вопросу владельца: тему по смыслу выбирает агент, угаданная по словам тема это только подсказка.

    Короткий запрос (несколько слов из закона) список не вызывает: агент уже знает, что ищет."""
    if len(question.split()) < MENU_MIN_WORDS:
        return ""
    guessed = [f"{i} «{t.what}»" for i, t in enumerate(load(), 1) if t.matches(question)]
    head = (f"Тема угадана по словам: {'; '.join(guessed)}. Её нормы стоят первыми, но слова могли обмануть: "
            "сверь с самой ситуацией. Не та тема: пропусти её нормы. "
            if guessed else "Тема по словам не найдена. ")
    return (head + "Прочитай список: если вопрос по смыслу об одной из тем (или о двух), "
            "открой её нормы: src.cli topics НОМЕР. Если ни одна не подходит, не выбирай никакую.\n"
            + "\n".join(f"  {i}. {t.what}" for i, t in enumerate(load(), 1)))


def listing() -> str:
    """Все темы с нормами для агента: слова вопроса могли не совпасть с таблицей, а смысл совпадает."""
    return "\n".join(f"{i}. {t.what}: " + "; ".join(f"article {c} {a} (ч. {p}{', uz' if c in UZ_ONLY else ''})" for c, a, p in t.norms)
                     for i, t in enumerate(load(), 1))
