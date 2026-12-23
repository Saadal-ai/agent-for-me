"""Связи между актами: какие нормы других актов ссылаются на статью (шаг 2 плана владельца, 23.12.2026).

Поиск по словам находит статью кодекса, но не видит постановление или положение, которое к ней
отсылает или её уточняет (урок с автобусной полосой: послабление жило в постановлении Кабмина).
Здесь без модели извлекаются явные ссылки вида «статьей 128^6 Кодекса об административной
ответственности» или «пункта 91 Правил дорожного движения» и складываются в таблицу xrefs.
`src.cli article` показывает по ней блок «Ссылаются на эту норму».
"""
from __future__ import annotations

import re

SCHEMA = """
CREATE TABLE IF NOT EXISTS xrefs (
    src_code TEXT, src_article TEXT, src_part INTEGER, language TEXT,
    dst_code TEXT, dst_article TEXT
);
CREATE INDEX IF NOT EXISTS xrefs_dst ON xrefs(dst_code, dst_article);
"""

# Название акта в родительном или творительном падеже → код. Более длинные названия раньше коротких.
ACT_NAMES_RU = [
    (r"Уголовно-процессуальн\w+ кодекс\w*", "UPK"),
    (r"Уголовн\w+ кодекс\w*", "UK"),
    (r"Гражданск\w+ процессуальн\w+ кодекс\w*", "GPK"),
    (r"Гражданск\w+ кодекс\w*", "GRK"),
    (r"Кодекс\w* (?:Республики Узбекистан )?об административной ответственности", "KoAP"),
    (r"Кодекс\w* (?:Республики Узбекистан )?об административном судопроизводстве", "KAS"),
    (r"Трудов\w+ кодекс\w*", "TK"),
    (r"Налогов\w+ кодекс\w*", "NK"),
    (r"Семейн\w+ кодекс\w*", "SK"),
    (r"Жилищн\w+ кодекс\w*", "ZHK"),
    (r"Земельн\w+ кодекс\w*", "ZEMK"),
    (r"Градостроительн\w+ кодекс\w*", "GRADK"),
    (r"Экономическ\w+ процессуальн\w+ кодекс\w*", "EPK"),
    (r"Правил\w* дорожного движения", "PDD"),
    (r"Конституци\w+", "KONST"),
    (r"Закона? (?:Республики Узбекистан )?«О защите прав потребителей»", "ZPP"),
]
ACT_NAMES_UZ = [
    (r"Маъмурий жавобгарлик тўғрисидаги кодекс\w*", "KoAP"),
    (r"Йўл ҳаракати қоидалари\w*", "PDD"),
    (r"Жиноят-процессуал кодекс\w*", "UPK"),
    (r"Жиноят кодекс\w*", "UK"),
    (r"Фуқаролик процессуал кодекс\w*", "GPK"),
    (r"Фуқаролик кодекс\w*", "GRK"),
    (r"Меҳнат кодекс\w*", "TK"),
    (r"Солиқ кодекс\w*", "NK"),
    (r"Оила кодекс\w*", "SK"),
    (r"Уй-жой кодекс\w*", "ZHK"),
    (r"Ер кодекс\w*", "ZEMK"),
]
NUM = r"\d+(?:\s?\^\s?\d+)?"
LIST = rf"{NUM}(?:\s*(?:,|и|ва)\s*{NUM})*"
# ru: «статьи 125, 125^1 и 126 Кодекса ...», «пунктом 91 Правил дорожного движения»
REF_RU = re.compile(
    rf"(?:стать\w*|пункт\w*)\s+(?P<nums>{LIST})(?:[^.;«»]{{0,40}}?)\s(?P<act>"
    + "|".join(f"(?:{p})" for p, _ in ACT_NAMES_RU) + ")", re.I)
# uz: «Маъмурий жавобгарлик тўғрисидаги кодексининг 128^6-моддаси», «Йўл ҳаракати қоидаларининг 91-банди»
REF_UZ = re.compile(
    r"(?P<act>" + "|".join(f"(?:{p})" for p, _ in ACT_NAMES_UZ) + rf")\w*\s+(?P<nums>{LIST})\s*-\s*(?:модда|банд)", re.I)


def _code_of(name: str, table) -> str | None:
    for pat, code in table:
        if re.fullmatch(pat, name, re.I) or re.match(pat, name, re.I):
            return code
    return None


def extract(text: str, language: str) -> list[tuple[str, str]]:
    """[(код акта, статья или пункт)] явных ссылок на другие акты в тексте фрагмента."""
    out = []
    rx, table = (REF_UZ, ACT_NAMES_UZ) if language.startswith("uz") else (REF_RU, ACT_NAMES_RU)
    for m in rx.finditer(text):
        code = _code_of(m.group("act"), table)
        if not code:
            continue
        for n in re.findall(NUM, m.group("nums")):
            out.append((code, re.sub(r"\s", "", n)))
    return out


def build(con) -> int:
    """Пересобрать таблицу xrefs по всем фрагментам базы. Ссылки акта на самого себя не хранятся."""
    con.executescript(SCHEMA)
    con.execute("DELETE FROM xrefs")
    rows = []
    for code, art, part, lang, text in con.execute(
            "SELECT code, article, part, language, text FROM fragments"):
        for dst, dart in extract(text or "", lang):
            if dst != code:
                rows.append((code, art, part, lang, dst, dart))
    con.executemany("INSERT INTO xrefs VALUES (?,?,?,?,?,?)", rows)
    con.commit()
    return len(rows)


def inbound(con, code: str, article: str, language: str = "ru", limit: int = 12) -> list[tuple[str, str, int]]:
    """Нормы других актов, которые ссылаются на статью code/article: [(код, статья, часть)]."""
    con.executescript(SCHEMA)
    # Язык не фильтруем: акт только на узбекском (ПКМ, положения МЮ) тоже должен быть виден из русской статьи.
    q = ("SELECT DISTINCT src_code, src_article, src_part FROM xrefs WHERE dst_code=? AND dst_article=? "
         "ORDER BY src_code, CAST(src_article AS INTEGER), src_part LIMIT ?")
    return [tuple(r) for r in con.execute(q, (code, article, limit))]
