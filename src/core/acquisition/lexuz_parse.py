"""Разбор HTML-страницы акта с lex.uz на статьи и части.

Падает громко (LexuzParseError), если структура страницы изменилась,
а не возвращает мусор (LEGAL_AGENT_SPEC.md, раздел 6).
Работает только с инертным текстом: ничего из страницы не исполняется.
"""
from __future__ import annotations

import hashlib
import html
import re
from dataclasses import dataclass, field, asdict

ELEM_RE = re.compile(
    r'<div class="([A-Z_]+)[^"]*"[^>]*>'  # внешний блок с классом
    r'(?:(?!<div name=).)*?'  # панель кнопок lex.uz
    r'<div name="([^"]+)" id="[^"]*">(.*?)</div>',
    re.S,
)
SUP_RE = re.compile(r"<sup>\s*([^<]*?)\s*</sup>")
TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"[ \t\xa0]+")

# Заголовки статей на трёх языках lex.uz.
ARTICLE_RES = [
    re.compile(r"^Статья\s+(\d+(?:\^\d+)?)\.\s*(.*)$"),  # ru
    re.compile(r"^(\d+(?:\^\d+)?)-модда\.\s*(.*)$"),  # uz кириллица
    re.compile(r"^(\d+(?:\^\d+)?)-modda\.\s*(.*)$"),  # uz латиница
    re.compile(r"^Article\s+(\d+(?:\^\d+)?)\.\s*(.*)$"),  # en
]
CHAPTER_RE = re.compile(r"^(Глава|Раздел|Боб|Bob|Бўлим|Bo‘lim|Bo'lim|Chapter|Section)\b", re.I)

# Классы блоков. Неизвестный класс с текстом = изменилась вёрстка → ошибка.
TEXT_CLASSES = {"ACT_TEXT", "BY_DEFAULT", "TEXT_DEFAULT", "ACT_FORM", "ACT_ESSENTIAL_ELEMENTS"}
HEADER_CLASSES = {"CLAUSE_DEFAULT", "ARTICLE", "CLAUSE"}
CHAPTER_CLASSES = {"CHAPTER", "SECTION", "TEXT_HEADER_DEFAULT", "ACT_TITLE", "ACT_TITLE_APPL",
                   "PART", "SUBSECTION", "PARAGRAPH", "ACT_TITLE_DEFAULT", "TITLE"}
NOTE_CLASSES = {"CHANGES_ORIGINS", "COMMENT", "COMMENTLEXUZ", "PUBLICATION_ORIGIN", "SIGNATURE",
                "ACCEPTING_BODY", "ACT_EMBLEM", "APPL_BANNER", "APPL_BANNER_TABLE", "TABLE_STD",
                "ACT_SIGNATURE", "NUMBER_DATE", "SIGNATURE_LONG", "INDEXES_ON_REF"}


class LexuzParseError(RuntimeError):
    pass


@dataclass
class Fragment:
    code: str
    act_id: str
    article: str
    part: int
    text: str
    language: str
    source_url: str
    fetched_at: str
    article_title: str = ""
    chapter: str = ""
    elem_id: str = ""
    status: str = "действует"
    edition_from: str = ""
    edition_to: str = ""
    unofficial_translation: bool = False
    notes: list[str] = field(default_factory=list)
    hash: str = ""

    def to_dict(self) -> dict:
        d = asdict(self)
        d["notes"] = "\n".join(self.notes)
        return d


def clean(fragment_html: str) -> str:
    s = SUP_RE.sub(lambda m: "^" + m.group(1), fragment_html)
    s = html.unescape(TAG_RE.sub("", s))
    return WS_RE.sub(" ", s).strip()


def iter_blocks(page_html: str):
    for m in ELEM_RE.finditer(page_html):
        yield m.group(1), m.group(2), clean(m.group(3))


def match_article(text: str):
    for rx in ARTICLE_RES:
        m = rx.match(text)
        if m:
            return m.group(1), m.group(2).strip()
    return None


def parse_act(page_html: str, *, code: str, act_id: str, language: str, source_url: str,
              fetched_at: str, edition_date: str = "", min_articles: int = 1) -> list[Fragment]:
    frags: list[Fragment] = []
    chapter = ""
    cur_art: tuple[str, str] | None = None
    part = 0
    unknown: dict[str, int] = {}
    pending_future = ""
    for cls, elem_id, text in iter_blocks(page_html):
        if not text:
            continue
        art = match_article(text) if cls in HEADER_CLASSES | TEXT_CLASSES else None
        if art:
            cur_art, part = art, 0
            continue
        if cls in CHAPTER_CLASSES or (cls in TEXT_CLASSES and CHAPTER_RE.match(text) and len(text) < 200):
            chapter = text
            continue
        if cls in NOTE_CLASSES:
            if text.startswith("Смотрите на изменения, вступающие в силу"):
                pending_future = text
            # Пометка lex.uz «Неофициальный перевод…» стоит ПОСЛЕ части, к которой относится.
            if "еофициальный перевод" in text and frags and cur_art and frags[-1].article == cur_art[0]:
                frags[-1].unofficial_translation = True
                frags[-1].notes.append(text)
            # Пометку об изменении («в редакции Закона…») прикрепляем к последней части.
            if cls == "CHANGES_ORIGINS" and frags and cur_art and frags[-1].article == cur_art[0]:
                frags[-1].notes.append(text)
            continue
        if cls in TEXT_CLASSES:
            if cur_art is None:
                continue  # преамбула до первой статьи
            part += 1
            f = Fragment(code=code, act_id=act_id, article=cur_art[0], article_title=cur_art[1],
                         part=part, text=text, language=language, source_url=source_url,
                         fetched_at=fetched_at, chapter=chapter, elem_id=elem_id,
                         edition_from=edition_date, unofficial_translation=False)
            if pending_future:
                f.notes.append(pending_future)
                pending_future = ""
            f.hash = hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
            frags.append(f)
            continue
        unknown[cls] = unknown.get(cls, 0) + 1
    if unknown:
        # Незнакомые блоки с текстом: структура lex.uz могла поменяться.
        big = {k: v for k, v in unknown.items() if v > 3}
        if big:
            raise LexuzParseError(f"Незнакомые классы блоков lex.uz: {big}. Обнови парсер.")
    n_articles = len({f.article for f in frags})
    if n_articles < min_articles:
        raise LexuzParseError(
            f"Найдено статей: {n_articles}, ожидалось не меньше {min_articles}. "
            "Страница не та или вёрстка изменилась.")
    return frags


def future_change_dates(page_html: str) -> list[str]:
    """Даты будущих редакций (ссылки lx_next_ver «изменения, вступающие в силу с …»)."""
    dates = set(re.findall(r'ONDATE=(\d\d\.\d\d\.\d{4})[^"]*" class="lx_next_ver"', page_html))
    return sorted(dates, key=lambda d: d[6:] + d[3:5] + d[:2])
