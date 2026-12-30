"""Разбор HTML-страницы акта с lex.uz на статьи и части (кодексы, законы)
или на пункты (постановления: ПДД и подобные, structure="points").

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
    r'<div name="([^"]+)" id="[^"]*"[^>]*>(.*?)</div>',
    re.S,
)
SUP_RE = re.compile(r"<sup>\s*([^<]*?)\s*</sup>")
TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"[ \t\xa0]+")

# Заголовки статей на трёх языках lex.uz.
ARTICLE_RES = [
    re.compile(r"^Стать(?:я)?\s+(\d+(?:\^\d+)?)\s*\.\s*(.*)$"),  # ru; «Стать 419^25.»: опечатка lex.uz в ГПК
    re.compile(r"^(\d+(?:\^\d+)?)\s*-\s*модда\.\s*(.*)$"),  # uz кириллица («184<sup>3</sup> -модда» с пробелом)
    re.compile(r"^(\d+(?:\^\d+)?)\s*-\s*modda\.\s*(.*)$"),  # uz латиница
    re.compile(r"^Article\s+(\d+(?:\^\d+)?)\s*\.\s*(.*)$"),  # en
]
# 23.12.2026: в ЗРУ-1137 (ООО) у ст. 5 на lex.uz нет точки: «Статья 5 Фирменное наименование…». Только для блоков
# класса «заголовок»: в обычном тексте «Статья 5 Закона…» это ссылка, а не начало статьи.
HEADING_NO_DOT_RE = re.compile(r"^Статья\s+(\d+(?:\^\d+)?)\s+([А-ЯЁ].*)$")
# 30.12.2026: в Минской конвенции заголовки статей стоят в блоках класса «подзаголовок», номер и название
# разделены переносом строки, который пропадает: «Статья 5Порядок сношений».
TREATY_HEADING_RE = re.compile(r"^(?:Статья\s+(\d+(?:\^\d+)?)|(\d+(?:\^\d+)?)\s*-\s*модда)\s*\.?\s*([А-ЯЁЎҚҒҲ].*)$")
HEADING_LIKE_RE = re.compile(r"^(?:Статья|Article)\s+\d|^\d+(?:\^\d+)?\s*-?\s*(?:модда|modda)", re.I)
CHAPTER_RE = re.compile(r"^(Глава|Раздел|Боб|Bob|Бўлим|Bo‘lim|Bo'lim|Chapter|Section)\b", re.I)

# Классы блоков. Неизвестный класс с текстом = изменилась вёрстка → ошибка.
TEXT_CLASSES = {"ACT_TEXT", "BY_DEFAULT", "TEXT_DEFAULT", "ACT_FORM", "ACT_ESSENTIAL_ELEMENTS"}
HEADER_CLASSES = {"CLAUSE_DEFAULT", "ARTICLE", "CLAUSE"}
CHAPTER_CLASSES = {"CHAPTER", "SECTION", "TEXT_HEADER_DEFAULT", "ACT_TITLE", "ACT_TITLE_APPL",
                   "PART", "SUBSECTION", "PARAGRAPH", "ACT_TITLE_DEFAULT", "TITLE"}
NOTE_CLASSES = {"CHANGES_ORIGINS", "COMMENT", "COMMENTLEXUZ", "PUBLICATION_ORIGIN", "SIGNATURE",
                "ACCEPTING_BODY", "ACT_EMBLEM", "APPL_BANNER", "APPL_BANNER_TABLE", "TABLE_STD",
                "ACT_SIGNATURE", "NUMBER_DATE", "SIGNATURE_LONG", "INDEXES_ON_REF",
                "UNOFFIAL", "GRIF_PARLAMENT", "ACT_ESSENTIAL_ELEMENTS_NUM", "APPL_BANNER_LANDSCAPE_TITLE",
                "APPL_BANNER", "TEXT_CENTER", "TEXT_BOLD_CENTER", "FOOTNOTE"}


# Раздел «Правовое значение терминов» (УК, раздел VIII) идёт после последней статьи и свёрстан
# таблицами (TABLE_STD): «Термин — определение». Храним его как псевдостатью «терм», иначе
# часть абзацев приписывалась последней статье (ст. 302), а табличные пропадали.
TERMS_RE = re.compile(r"ЗНАЧЕНИЕ ТЕРМИНОВ|АТАМАЛАРНИНГ\s*ҲУҚУҚИЙ|ATAMALARNING\s*HUQUQIY", re.I)
TERMS_ARTICLE = "терм"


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
              fetched_at: str, edition_date: str = "", min_articles: int = 1,
              structure: str = "articles", appendix: int = 1,
              appendix_table: bool | str = False, appendix_only: list | None = None) -> list[Fragment]:
    """appendix_table (только для structure="articles"): после подписи закона статьи кончаются,
    а приложение-таблица («Перечень медицинских противопоказаний» к Закону «О дорожном движении»)
    становится псевдостатьёй «прил1» с частями по разделам таблицы. Без флага подпись, реквизиты
    и приложение приписывались последней статье.
    appendix_table="items": то же, но часть = строка таблицы с номером раздела впереди (ставки госпошлины).
    appendix_table="rows": несколько приложений с номерами («ПРИЛОЖЕНИЕ № 2 к Закону…», ЗРУ-701):
    «прил1»…«прилN», часть = одна запись таблицы (`_table_items`)."""
    if structure == "points":
        return parse_points(page_html, code=code, act_id=act_id, language=language, source_url=source_url,
                            fetched_at=fetched_at, edition_date=edition_date, min_points=min_articles)
    if structure == "std_points":
        return parse_std_points(page_html, code=code, act_id=act_id, language=language, source_url=source_url,
                                fetched_at=fetched_at, edition_date=edition_date, min_points=min_articles,
                                appendix=appendix, tables=appendix_table, only=appendix_only)
    if structure == "accounts":
        return parse_accounts(page_html, code=code, act_id=act_id, language=language, source_url=source_url,
                              fetched_at=fetched_at, edition_date=edition_date, min_accounts=min_articles)
    if structure != "articles":
        raise LexuzParseError(f"Неизвестная структура акта: {structure}")
    frags: list[Fragment] = []
    chapter = ""
    cur_art: tuple[str, str] | None = None
    part = 0
    unknown: dict[str, int] = {}
    pending_future = ""
    for cls, elem_id, text in iter_blocks(page_html):
        if not text:
            continue
        if appendix_table and cls == "SIGNATURE" and cur_art is not None:
            cur_art = None  # подпись: дальше реквизиты закона, а не текст статьи
            continue
        if appendix_table == "rows" and cls in BANNER_CLASSES:
            num = _APPL_NUM_RE.search(text)
            if not num:
                raise LexuzParseError(f"Не понял номер приложения: {text[:80]!r}")
            cur_art, part = (f"прил{num.group(1) or num.group(2)}", "Приложение"), 0
            continue
        if appendix_table == "rows" and cur_art is not None and cur_art[0].startswith("прил"):
            if cls == "ACT_TITLE_APPL":
                cur_art = (cur_art[0], f"Приложение. {text}")
            elif cls in TEXT_CLASSES | {"TABLE_STD"}:
                for row in _table_items(page_html, elem_id):
                    part += 1
                    f = Fragment(code=code, act_id=act_id, article=cur_art[0], article_title=cur_art[1], part=part,
                                 text=row, language=language, source_url=source_url, fetched_at=fetched_at,
                                 chapter=cur_art[1], elem_id=elem_id, edition_from=edition_date,
                                 unofficial_translation=False)
                    f.hash = hashlib.sha256(row.encode("utf-8")).hexdigest()[:16]
                    frags.append(f)
            elif "еофициальный перевод" in text:
                for f in frags:
                    if f.article == cur_art[0]:
                        f.unofficial_translation = True
            continue
        if appendix_table and cls == "ACT_TITLE_APPL":
            # ru: «ПЕРЕЧЕНЬ» отдельным блоком перед названием («медицинских противопоказаний…»)
            title = f"Перечень {text}" if text[:1].islower() else text
            cur_art, part = ("прил1", f"Приложение. {title}"), 0
            continue
        if appendix_table and cur_art is not None and cur_art[0] == "прил1" and cls == "ACT_FORM" and len(text) < 20:
            continue  # «ПЕРЕЧЕНЬ» / «РЎЙХАТИ»
        if appendix_table and cur_art is not None and cur_art[0] == "прил1" and cls in TEXT_CLASSES | {"TABLE_STD"}:
            sects = _table_sections(text)
            if appendix_table == "items" and (items := _table_items(page_html, elem_id)):
                # таблица ставок одной строкой в 78 тыс. знаков (ЗРУ-600 о госпошлине): часть = строка
                # таблицы, к подпункту приписан раздел («5. Регистрация актов гражданского состояния…»)
                sects, head, sub = [], "", ""
                for row in items:
                    if re.match(r"\d+(?:\^\d+)?\.\s", row) and " | " not in row:
                        head, sub = row, ""
                        sects.append(row)
                        continue
                    lettered = re.match(r"[а-яёa-zʻ‘'ўқғҳ]{1,2}(?:\^\d+)?\)\s", row, re.I)
                    if lettered:
                        sub = row if " | " not in row else ""
                    elif sub:
                        row = f"{sub.rstrip(':')}: {row}"  # «по взаимному согласию…» под «б) за регистрацию расторжения брака»
                    sects.append(f"{head.rstrip(':')}: {row}" if head else row)
            for sect in sects:
                part += 1
                f = Fragment(code=code, act_id=act_id, article=cur_art[0], article_title=cur_art[1],
                             part=part, text=sect, language=language, source_url=source_url,
                             fetched_at=fetched_at, chapter=cur_art[1], elem_id=elem_id,
                             edition_from=edition_date, unofficial_translation=False)
                f.hash = hashlib.sha256(sect.encode("utf-8")).hexdigest()[:16]
                frags.append(f)
            continue
        art = match_article(text) if cls in HEADER_CLASSES | TEXT_CLASSES else None
        if not art and cls in HEADER_CLASSES and (m := HEADING_NO_DOT_RE.match(text)):
            art = m.group(1), m.group(2).strip()
        if not art and cls == "TEXT_HEADER_DEFAULT" and (m := TREATY_HEADING_RE.match(text)):
            num = m.group(1) or m.group(2)
            if re.fullmatch(r"\d{3}", num):
                num = f"{num[:2]}^{num[2]}"  # ru: «Статья 221» между 22 и 23, индекс потерян при вёрстке
            elif cur_art is not None and num == cur_art[0]:
                num = str(int(num) + 1)  # uz: ст. 57 подписана на lex.uz второй раз как 56
            art = num, m.group(3).strip()
        if art:
            cur_art, part = art, 0
            continue
        if cls in HEADER_CLASSES and HEADING_LIKE_RE.match(text):
            # заголовок статьи, который ни одно правило не узнало: иначе статья тихо пропадёт,
            # а её части припишутся предыдущей (так было со ст. 184^3 в узбекском КоАП)
            raise LexuzParseError(f"Нераспознанный заголовок статьи: {text[:80]!r}. Обнови ARTICLE_RES.")
        if cls in CHAPTER_CLASSES or (cls in TEXT_CLASSES and CHAPTER_RE.match(text) and len(text) < 200):
            chapter = text
            if TERMS_RE.search(text):
                cur_art, part = (TERMS_ARTICLE, text), 0
            continue
        in_terms = cur_art is not None and cur_art[0] == TERMS_ARTICLE
        if cls in NOTE_CLASSES and not (in_terms and cls == "TABLE_STD"):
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
        if in_terms:
            # таблица «термин | — | определение»: ячейки в одну строку, без невидимых меток направления
            text = re.sub(r"\s+", " ", text.replace("\u200e", "")).strip()
            text = re.sub(r"\s*—\s*", " — ", text, count=1)
        if cls in TEXT_CLASSES or (in_terms and cls == "TABLE_STD"):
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


ROMAN_RE = re.compile(r"^[IVXLC]+\.\s")


def _table_sections(text: str) -> list[str]:
    """Таблица приложения одной строкой со строками через переносы: части = разделы таблицы
    («I. Наркологические заболевания» и все строки до следующего раздела). Заголовок таблицы
    («№», «Название заболеваний») и одиночные номера строк («1.») отбрасываются."""
    rows = [re.sub(r"\s+", " ", r).strip() for r in text.split("\n")]
    rows = [r for r in rows if r and not re.fullmatch(r"(?:№|Т/р|T/r|\d+\.?)", r)]
    sections: list[list[str]] = []
    for r in rows:
        if ROMAN_RE.match(r) or not sections:
            sections.append([r])
        else:
            sections[-1].append(r)
    # первый «раздел» до римской цифры: шапка таблицы («Название заболеваний»), если в нём одна строка
    if len(sections) > 1 and len(sections[0]) == 1 and not ROMAN_RE.match(sections[0][0]):
        sections = sections[1:]
    return ["; ".join(sec) for sec in sections]


def future_change_dates(page_html: str) -> list[str]:
    """Даты будущих редакций (ссылки lx_next_ver «изменения, вступающие в силу с …»)."""
    dates = set(re.findall(r'ONDATE=(\d\d\.\d\d\.\d{4})[^"]*" class="lx_next_ver"', page_html))
    return sorted(dates, key=lambda d: d[6:] + d[3:5] + d[:2])


# ---------------------------------------------------------------------------
# Постановления, разбитые на пункты (ПДД: постановление КМ № 172 и приложения).
#
# Идентификаторы (поле article):
#   "1".."N"        пункты самих Правил (приложение № 1 к постановлению);
#   "прил1".."прилK" приложения к Правилам (знаки, разметка, неисправности…), части = абзацы;
#   "пост1".."постM" пункты самого постановления (там, например, ограничения скорости).
# Прочие приложения к постановлению (перечень утративших силу актов) пропускаются.
# Нумерация пунктов Правил обязана строго возрастать: иначе вёрстка изменилась → ошибка.

# «117.Текст» без пробела тоже встречается (узб. ПДД); «1.2.» (подпункт знака) не пункт.
POINT_RE = re.compile(r"^(\d+(?:\^\d+)?)\.(?!\d)\s*(.*)$", re.S)
BANNER_CLASSES = {"APPL_BANNER_LANDSCAPE_TITLE", "APPL_BANNER"}
_RESOLUTION_RE = re.compile(r"постановлени|қарорига|qaroriga", re.I)
_APPL_NUM_RE = re.compile(r"№\s*(\d+)|(\d+)\s*-\s*(?:ИЛОВА|илова|ilova)", re.I)
_OWN_APPL_RE = re.compile(r"№\s*(\d+[а-я]?)|(\d+[а-я]?)\s*-\s*ИЛОВА", re.I)  # «№ 6а к Положению», «6а-ИЛОВА»
POINT_TEXT_CLASSES = TEXT_CLASSES | {"FOOTNOTE"}
POINT_SKIP_CLASSES = NOTE_CLASSES - {"FOOTNOTE"} | HEADER_CLASSES


def _point_key(num: str) -> tuple[int, int]:
    a, _, b = num.partition("^")
    return int(a), int(b or 0)


def _banner(text: str) -> tuple[str, int]:
    m = _APPL_NUM_RE.search(text)
    if not m:
        raise LexuzParseError(f"Не понял баннер приложения: {text[:80]!r}")
    n = int(m.group(1) or m.group(2))
    return ("resolution" if _RESOLUTION_RE.search(text) else "rules"), n


def parse_points(page_html: str, *, code: str, act_id: str, language: str, source_url: str,
                 fetched_at: str, edition_date: str = "", min_points: int = 1) -> list[Fragment]:
    frags: list[Fragment] = []
    segment = "body"  # body → rules (прил. 1 к постановлению) → appl:N (прил. к Правилам) → skip
    seg_title = ""
    chapter = ""
    cur: str | None = None
    part = 0
    last_key: tuple[int, int] | None = None
    unofficial_doc = False
    unknown: dict[str, int] = {}
    pending_future = ""
    seen_rules = False

    def add(article: str, text: str, elem_id: str, title: str) -> None:
        nonlocal part
        part += 1
        f = Fragment(code=code, act_id=act_id, article=article, article_title=title, part=part, text=text,
                     language=language, source_url=source_url, fetched_at=fetched_at, chapter=chapter,
                     elem_id=elem_id, edition_from=edition_date, unofficial_translation=unofficial_doc)
        nonlocal pending_future
        if pending_future:
            f.notes.append(pending_future)
            pending_future = ""
        f.hash = hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
        frags.append(f)

    for cls, elem_id, text in iter_blocks(page_html):
        if cls == "UNOFFIAL" and not frags:
            unofficial_doc = True  # пометка lex.uz над всем документом
            continue
        if not text:
            continue
        if cls in BANNER_CLASSES:
            level, n = _banner(text)
            if level == "resolution" and n == 1:
                segment, seen_rules = "rules", True
            elif level == "rules" and seen_rules:
                segment = f"appl{n}"
            else:
                segment = "skip"
            cur, part, chapter, seg_title = None, 0, "", text
            if segment.startswith("appl"):
                cur = "прил" + segment[4:]  # у некоторых приложений нет отдельного заголовка
            continue
        if segment == "skip":
            continue
        if cls == "ACT_TITLE_APPL":
            seg_title = text
            continue
        if cls in CHAPTER_CLASSES:
            chapter = text
            continue
        if cls in NOTE_CLASSES and cls != "FOOTNOTE":
            if text.startswith("Смотрите на изменения, вступающие в силу"):
                pending_future = text
            if cls == "CHANGES_ORIGINS" and frags and cur and frags[-1].article == cur:
                frags[-1].notes.append(text)
            continue
        if cls not in POINT_TEXT_CLASSES:
            unknown[cls] = unknown.get(cls, 0) + 1
            continue
        if segment.startswith("appl"):
            add(cur, text, elem_id, seg_title)
            continue
        m = POINT_RE.match(text) if cls == "ACT_TEXT" else None
        if segment == "rules" and m:
            key = _point_key(m.group(1))
            if last_key is not None and key <= last_key:
                raise LexuzParseError(
                    f"Нумерация пунктов не возрастает: {m.group(1)} после {last_key}. Вёрстка изменилась?")
            last_key = key
            cur, part = m.group(1), 0
            add(cur, m.group(2).strip(), elem_id, chapter)
            continue
        if segment == "body" and m:
            cur, part = "пост" + m.group(1), 0
            add(cur, m.group(2).strip(), elem_id, "")
            continue
        if cur is None:
            continue  # преамбула постановления, текст до первого пункта
        add(cur, text, elem_id, frags[-1].article_title if frags else "")
    big = {k: v for k, v in unknown.items() if v > 3}
    if big:
        raise LexuzParseError(f"Незнакомые классы блоков lex.uz: {big}. Обнови парсер.")
    nums = {_point_key(f.article)[0] for f in frags if f.article[:1].isdigit()}
    gaps = sorted(set(range(1, max(nums, default=0) + 1)) - nums)
    if gaps:
        raise LexuzParseError(f"Пропущены пункты Правил: {gaps[:20]}. Парсер не узнал их заголовки.")
    n_points = len({f.article for f in frags if f.article[:1].isdigit()})
    if not seen_rules or n_points < min_points:
        raise LexuzParseError(
            f"Найдено пунктов Правил: {n_points}, ожидалось не меньше {min_points}. "
            "Страница не та или вёрстка изменилась.")
    return frags


ACCOUNT_HEAD_RE = re.compile(r"^(?P<title>.+?)\s*\((?P<code>\d{3,4})\)$")
SECTION_RE = re.compile(r"^(\d+)-(боб|§)\.?\s", re.I)


def parse_accounts(page_html: str, *, code: str, act_id: str, language: str, source_url: str,
                   fetched_at: str, edition_date: str = "", min_accounts: int = 1) -> list[Fragment]:
    """НСБУ 21 (план счетов и инструкция): «статья» = группа счетов по заголовку «Название (0100)»,
    части = абзацы инструкции под ним. Абзацы параграфа до первого счёта идут в статью «§N» (общие положения
    параграфа), вступление инструкции в статью «0». Таблица плана счетов (TABLE_STD) пропускается:
    те же счета перечислены в тексте инструкции. Приложение со списком утративших силу актов не берётся."""
    frags: list[Fragment] = []
    chapter, cur, part, sect = "", None, 0, 0
    started = False
    for m_el in ELEM_RE.finditer(page_html):
        cls, elem_id, raw = m_el.group(1), m_el.group(2), m_el.group(3)
        text = clean(raw)
        if not text:
            continue
        if cls == "TABLE_STD" and started and cur:
            # таблица «примеры корреспонденции»: строка = № | содержание операции | Дебет | Кредит
            for row in re.findall(r"<tr[^>]*>(.*?)</tr>", raw, re.S):
                cells = [clean(c) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, re.S)]
                if len(cells) == 4 and re.match(r"^\d+\.?$", cells[0]):
                    part += 1
                    t = f"Мисол {cells[0].rstrip('.')}. {cells[1]} — Дебет: {cells[2]}; Кредит: {cells[3]}"
                    f = Fragment(code=code, act_id=act_id, article=cur[0], article_title=cur[1], part=part, text=t,
                                 language=language, source_url=source_url, fetched_at=fetched_at, chapter=chapter,
                                 elem_id=elem_id, edition_from=edition_date, unofficial_translation=False)
                    f.hash = hashlib.sha256(t.encode("utf-8")).hexdigest()[:16]
                    frags.append(f)
            continue
        if cls == "ACT_FORM" and text.upper() in ("ЙЎРИҚНОМА", "ИНСТРУКЦИЯ"):
            started, cur, part = True, ("0", "Йўриқнома: умумий қоидалар"), 0
            continue
        if not started:
            continue
        if cls in ("APPL_BANNER_LANDSCAPE_TITLE", "ACT_TITLE_APPL") and frags:
            break  # следующее приложение (список утративших силу актов)
        if cls == "TEXT_HEADER_DEFAULT":
            m = SECTION_RE.match(text)
            if m and m.group(2) == "§":
                sect += 1
                cur, part = (f"§{sect}", text), 0
            chapter = text if not m or m.group(2).lower() == "боб" else f"{chapter.split(' / ')[0]} / {text}"
            continue
        if cls in ("TEXT_BOLD_CENTER", "TEXT_CENTER"):
            m = ACCOUNT_HEAD_RE.match(text)
            if m:
                cur, part = (m.group("code"), m.group("title")), 0
            continue
        if cls in TEXT_CLASSES and cur:
            part += 1
            f = Fragment(code=code, act_id=act_id, article=cur[0], article_title=cur[1], part=part, text=text,
                         language=language, source_url=source_url, fetched_at=fetched_at, chapter=chapter,
                         elem_id=elem_id, edition_from=edition_date, unofficial_translation=False)
            f.hash = hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
            frags.append(f)
    n = len({f.article for f in frags if f.article[:1].isdigit() and f.article != "0"})
    if n < min_accounts:
        raise LexuzParseError(f"Найдено групп счетов: {n}, ожидалось не меньше {min_accounts}.")
    return frags


# 23.12.2026: перед номером бывают невидимые метки направления (п. 53 ПКМ № 66), а после точки не бывает
# пробела («58^3.Чакана…», ПКМ № 75): без этого пункт приклеивался к предыдущему.
STD_POINT_RE = re.compile(r"^[\u200b-\u200f\ufeff\s]*(\d+(?:\^\d+)?)\.(?=\s|[А-ЯЁЎҚҒҲA-Z«])")


def _html_table_rows(page_html: str, elem_id: str) -> list[str]:
    """Строки таблицы из блока lex.uz с данным id: ячейки через « | », шапка остаётся первой строкой.
    Строка с меньшим числом ячеек (rowspan у первого столбца) получает первую ячейку из строки выше."""
    m = re.search(r'id="' + re.escape(elem_id) + r'".*?(<table.*?</table>)', page_html, re.S)
    if not m:
        return []
    rows, width, prev_first = [], 0, ""
    for tr in re.findall(r"<tr.*?</tr>", m.group(1), re.S):
        cells = [clean(c) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S)]
        cells = [c for c in cells if c]
        if not cells:
            continue
        width = max(width, len(cells))
        if len(cells) < width and prev_first:
            cells = [prev_first] + cells
        prev_first = cells[0]
        rows.append(" | ".join(cells))
    return rows


def _pull_nested(block: str) -> tuple[str, list[str]]:
    """Таблицы внутри ячеек (нормативы в п. 9 паспорта лицензии, ПКМ № 80): вынуть из блока.
    Возвращает блок без них и их записи; перед каждой стоит заголовок, который был над таблицей.
    Без этого строки вложенной таблицы шли под видом новых пунктов паспорта и сбивали нумерацию."""
    out, nested, depth, start, pos = [], [], 0, 0, 0
    for m in re.finditer(r"<table\b|</table>", block):
        if m.group(0) != "</table>":
            depth += 1
            if depth == 2:
                out.append(block[pos:m.start()])
                start = m.start()
            continue
        depth -= 1
        if depth == 1:
            paras = [re.sub(r"\s+", " ", clean(p)).strip() for p in re.split(r"</p>|<br\s*/?>|</div>", "".join(out)[-6000:])]
            head = next((p for p in reversed(paras) if p), "")
            table = block[start:m.end()]
            rows = [[re.sub(r"\s+", " ", clean(re.sub(r"</p>|<br\s*/?>", r" \g<0>", c))).strip()
                     for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S)]
                    for tr in re.findall(r"<tr.*?</tr>", table, re.S)]
            nested += [" | ".join([head] + [c for c in r if c]) for r in rows if any(r)]
            pos = m.end()
    return "".join(out) + block[pos:], nested


def _table_items(page_html: str, elem_id: str) -> list[str]:
    """Таблица блока с объединёнными ячейками (rowspan в любом столбце): строки одного номера становятся
    одной записью «1. | лицензия | подвид; подвид | орган; орган». Строка-раздел («I. Занятие без лицензии»)
    дописывается в начало следующих записей: без неё штраф 200 БРВ непонятно за что."""
    m = re.search(r'id="' + re.escape(elem_id) + r'"[^>]*>', page_html)
    if not m:
        return []
    end = page_html.find('lx_elem"', m.end())  # начало следующего блока: чужую таблицу не берём
    block, nested = _pull_nested(page_html[m.end():end if end > 0 else None])
    items: list[tuple[str, list[list[str]]]] = []  # (раздел, столбцы со значениями без повторов)
    section = ""
    for table in re.findall(r"<table.*?</table>", block, re.S):
        carry: dict[int, tuple[int, str]] = {}  # столбец → (сколько строк ещё, текст)
        for tr in re.findall(r"<tr.*?</tr>", table, re.S):
            row: dict[int, str] = {}
            same_item = 0 in carry
            fresh = re.findall(r"<t[dh]([^>]*)>(.*?)</t[dh]>", tr, re.S)
            col = 0
            for attrs, html_cell in fresh:
                while col in carry:
                    col += 1
                span = {k: int(v) for k, v in re.findall(r'(rowspan|colspan)="?(\d+)', attrs)}
                text = re.sub(r"\s+", " ", clean(re.sub(r"</p>|<br\s*/?>", r" \g<0>", html_cell))).strip()
                row[col] = text
                if ROMAN_RE.match(text) and len(fresh) > 1 and not re.match(r"\d", row.get(0, "")):  # раздел в шапке таблицы, под ним «Наименование лицензии»
                    section = re.sub(r"\s+", " ", clean(html_cell.split("</p>")[0])).strip()
                if span.get("rowspan", 1) > 1:
                    carry[col] = (span["rowspan"], text)
                col += span.get("colspan", 1)
            carry = {c: (n - 1, t) for c, (n, t) in carry.items() if n > 1}
            values = [v for v in row.values() if v]
            if not values:
                continue
            if len(values) == 1 and not same_item and ROMAN_RE.match(values[0]):
                section = values[0]
                continue
            if not same_item or not items:
                items.append((section, []))
            cols = items[-1][1]
            for c in sorted(row):
                while len(cols) <= c:
                    cols.append([])
                if row[c] and row[c] not in cols[c]:
                    cols[c].append(row[c])
    return [" | ".join(([sec] if sec else []) + [" ".join(c) for c in cols if c]) for sec, cols in items] + nested


def parse_std_points(page_html: str, *, code: str, act_id: str, language: str, source_url: str,
                     fetched_at: str, edition_date: str = "", min_points: int = 1, appendix: int = 1,
                     tables: bool | str = False, only: list | None = None) -> list[Fragment]:
    """Национальный стандарт (НСБУ) в приложении № 1 к приказу: «статья» = пункт стандарта («12.»),
    части = сам пункт и абзацы под ним до следующего пункта; заголовок статьи = глава («2-боб. …»).
    Текст приказа до приложения и следующие приложения (список утративших силу актов) не берутся.
    appendix: какое по счёту приложение брать (постановление КМ с несколькими положениями: каждое свой код);
    0: пункты самого постановления до первого приложения (ПКМ № 318, код KM318).
    Пометка lex.uz «Неофициальный перевод» над документом ставит флаг перевода всем частям.
    tables: приложения к самому Положению («низомга 2-илова»), идущие сразу за ним, с таблицей
    становятся псевдостатьями «прил1», «прил2»… (номер = номер приложения к Положению), часть = строка
    таблицы (ячейки через « | »; пустая первая ячейка строки берёт значение из строки выше: rowspan).
    tables="rows": то же, но часть = запись таблицы с любыми rowspan (`_table_items`; паспорта ПКМ № 86).
    only: номера приложений к Положению, которые брать с tables="rows"; остальные (бланки заявлений, образцы
    свидетельств) пропускаются, сноски под таблицей становятся частями (ПКМ № 66: сборы, сроки, уставный фонд)."""
    frags: list[Fragment] = []
    chapter, cur, part, appl = "", None, 0, 0
    form = ""
    table_art, table_title = "", ""
    n_rows: dict[str, int] = {}
    unofficial_doc = own_rules = False
    for cls, elem_id, text in iter_blocks(page_html):
        if not text:
            continue
        if cls == "UNOFFIAL" and appl == 0:
            unofficial_doc = True
            continue
        if cls == "APPL_BANNER_LANDSCAPE_TITLE":
            appl += 1
            if only and appl > appendix and frags:
                num = _OWN_APPL_RE.search(text)
                if not num or _RESOLUTION_RE.search(text):
                    break  # следующее приложение к самому постановлению
                num = num.group(1) or num.group(2)
                table_art, table_title = (f"прил{num}" if num in {str(x) for x in only} else ""), ""
                continue
            if tables == "rows" and appl > appendix and frags and re.search(r"паспортига|pasportiga|паспорту", text):
                table_art = ""  # приложение к паспорту документа (схемы, формы): пропускаем, приложения Положения идут дальше
                continue
            if appl > appendix and frags:
                if tables and not n_rows and re.match(r"ПРИЛОЖЕНИЕ\s*к Правилам|.*қоидалари\w*\s*ИЛОВА$", text):
                    own_rules, table_art = True, "прил1"  # единственное приложение к Правилам, без номера (ПКМ № 194)
                    continue
                own = re.search(r"(\d+)\s*-?\s*(?:ИЛОВА|илова|ilova|ILOVA|приложение|ПРИЛОЖЕНИЕ)", text)
                if not (tables and own and ("низом" in text.lower() or "nizom" in text.lower() or "положени" in text.lower())):
                    break
                table_art = "прил" + own.group(1)
            continue
        if tables == "rows" and appl > appendix:
            if only and cls == "ACT_FORM" and len(text) < 30 and not table_title:
                table_title = text.capitalize()  # «СРОКИ» отдельным блоком перед «установленные для…»
                continue
            if only and cls == "ACT_FORM" and len(text) < 30 and table_art and not n_rows.get(table_art):
                table_title += " " + text.lower()  # uz: «…учун белгиланган» и ниже «МУДДАТЛАР»
                continue
            if cls == "ACT_TITLE_APPL":
                table_title = f"{table_title} {text}" if only and table_title and text[:1].islower() else text
            if only and table_art and "еофициальный перевод" in text:
                for f in frags:
                    if f.article == table_art:
                        f.unofficial_translation = True
            if only and table_art and frags[-1].article == table_art and (
                    cls == "CHANGES_ORIGINS" or "еофициальный перевод" in text):
                frags[-1].notes.append(text)
            if table_art and (cls in TEXT_CLASSES | {"TABLE_STD"} or (only and cls == "FOOTNOTE")):
                for row in [text] if cls == "FOOTNOTE" else _table_items(page_html, elem_id):
                    n_rows[table_art] = n_rows.get(table_art, 0) + 1
                    f = Fragment(code=code, act_id=act_id, article=table_art, article_title=f"Приложение. {table_title}",
                                 part=n_rows[table_art], text=row, language=language, source_url=source_url,
                                 fetched_at=fetched_at, chapter=f"Приложение. {table_title}", elem_id=elem_id,
                                 edition_from=edition_date, unofficial_translation=unofficial_doc)
                    f.hash = hashlib.sha256(row.encode("utf-8")).hexdigest()[:16]
                    frags.append(f)
            continue
        if tables and appl > appendix:
            if cls == "ACT_TITLE_APPL":
                table_title = text
            # приложение «к Правилам» (ПКМ № 194): таблица размечена как BY_DEFAULT, сноски под ней тоже нужны
            rules = own_rules and cls in ("BY_DEFAULT", "FOOTNOTE")
            if cls == "TABLE_STD" or rules:
                rows = [text] if cls == "FOOTNOTE" else _html_table_rows(page_html, elem_id)
                for i, row in enumerate(rows, n_rows.get(table_art, 0) + 1):
                    if own_rules:
                        n_rows[table_art] = i
                    f = Fragment(code=code, act_id=act_id, article=table_art, article_title=f"Приложение. {table_title}",
                                 part=i, text=row, language=language, source_url=source_url, fetched_at=fetched_at,
                                 chapter=f"Приложение. {table_title}", elem_id=elem_id, edition_from=edition_date,
                                 unofficial_translation=unofficial_doc)
                    f.hash = hashlib.sha256(row.encode("utf-8")).hexdigest()[:16]
                    frags.append(f)
            continue
        if appl != appendix:
            continue
        if cls == "ACT_FORM" and not frags and len(text) < 20:
            form = text  # «ПОЛОЖЕНИЕ» отдельным блоком перед названием («о порядке доставления…»)
            continue
        if cls == "ACT_TITLE_APPL" and not frags:
            # заголовок приложения («Перечень товаров, не подлежащих обмену»): заголовок пунктов,
            # пока не встретилась глава; без него пункты перечня ищутся только по своему тексту
            chapter = f"{form.capitalize()} {text}" if form and text[:1].islower() else text
            continue
        if cls == "TEXT_HEADER_DEFAULT":
            chapter = text
            continue
        if appendix == 0 and cls == "ACT_TITLE" and not frags:
            chapter = text  # пункты самого постановления: заголовок = название постановления
            continue
        if appendix == 0 and cls in ("SIGNATURE", "ACT_ESSENTIAL_ELEMENTS", "ACT_ESSENTIAL_ELEMENTS_NUM"):
            break  # подпись и реквизиты не часть последнего пункта
        if cls not in TEXT_CLASSES:
            if cls == "CHANGES_ORIGINS" and frags:
                frags[-1].notes.append(text)
            # пометка lex.uz у отдельного абзаца («Неофициальный перевод. Абзац первый пункта 8 в редакции…»)
            # стоит после него (ПКМ № 975): флаг перевода только этой части
            if cls in ("COMMENT", "COMMENTLEXUZ") and "еофициальный перевод" in text and frags:
                frags[-1].unofficial_translation = True
                frags[-1].notes.append(text)
            continue
        m = STD_POINT_RE.match(text)
        if m:
            cur, part = m.group(1), 0
        if cur is None:
            continue
        part += 1
        f = Fragment(code=code, act_id=act_id, article=cur, article_title=chapter, part=part, text=text,
                     language=language, source_url=source_url, fetched_at=fetched_at, chapter=chapter,
                     elem_id=elem_id, edition_from=edition_date, unofficial_translation=unofficial_doc)
        f.hash = hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
        frags.append(f)
    n = len({f.article for f in frags})
    if n < min_points:
        raise LexuzParseError(f"Найдено пунктов стандарта: {n}, ожидалось не меньше {min_points}.")
    return frags
