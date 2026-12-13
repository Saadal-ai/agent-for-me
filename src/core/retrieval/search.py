"""Текстовый поиск по фрагментам (BM25 FTS5) с нормализацией запроса."""
from __future__ import annotations

from ..knowledge.normalize import normalize

# Синонимы бытового языка → термины кодекса (уровень A: можно настраивать без подтверждения).
SYNONYMS_RU = {
    "мент": "сотрудник органов внутренних дел",
    "полицейск": "органов внутренних дел",
    "гаишник": "органов внутренних дел",
    "дпс": "органов внутренних дел",
    "обыск": "досмотр",
    "провер": "досмотр",
    "осмотр": "досмотр",
    "обыскива": "досмотр",
    "свидетел": "понятых",
    "машин": "транспортных средств",
    "автомобил": "транспортных средств",
    "пожаловаться": "обжалованы",
    "жалоб": "обжалованы",
}


STOP_RU = set("и в во на с со по к ко у о об от до за из для без не ни ли же бы то это как что меня мне мой моя моё мои он она они его её их ему ей им вы вас вам я мы нас нам только можно нужно надо хочет хотят есть был была было были ещё уже очень просто тоже так там тут здесь глазами".split())


def synonym_phrases(q: str, language: str) -> list[str]:
    if language != "ru":
        return []
    low = q.lower()
    return [v for k, v in SYNONYMS_RU.items() if k in low]


def expand_query(q: str, language: str) -> str:
    return " ".join([q, *synonym_phrases(q, language)])


def search(con, query: str, *, language: str = "ru", code: str | None = None, k: int = 8, pool: int = 80):
    """BM25 даёт кандидатов, затем переранжирование по покрытию слов запроса:
    слова самого вопроса весят 1, каждая синоним-фраза целиком 0.5."""
    lang_db = "uz" if language.startswith("uz") else language
    if language == "ru":
        query = " ".join(w for w in query.split() if w.lower().strip(",.?!") not in STOP_RU)
    orig = list(dict.fromkeys(normalize(query, lang_db).split()))
    groups = [normalize(p, lang_db).split() for p in synonym_phrases(query, language)]
    syn = [t for t in dict.fromkeys(t for g in groups for t in g) if t not in orig]
    terms = orig + syn
    if not terms:
        return []
    match = " OR ".join(f'"{t}"*' if len(t) >= 4 else f'"{t}"' for t in terms)
    sql = ("SELECT f.*, bm25(fragments_fts, 1.0, 2.0) AS score, fragments_fts.norm AS norm, "
           "fragments_fts.title_norm AS tnorm FROM fragments_fts "
           "JOIN fragments f ON f.id = fragments_fts.rowid WHERE fragments_fts MATCH ? AND f.language=?")
    args: list = [match, lang_db]
    if code:
        sql += " AND f.code=?"
        args.append(code)
    rows = con.execute(sql + " ORDER BY score LIMIT ?", args + [pool]).fetchall()

    def coverage(r) -> float:
        words = set((r["norm"] + " " + r["tnorm"]).split())
        hit = lambda t: any(w.startswith(t) for w in words) if len(t) >= 4 else t in words
        # синоним-фраза считается одним понятием: 0.5 × доля её слов в тексте
        return sum(1.0 for t in orig if hit(t)) + sum(0.5 * sum(map(hit, g)) / len(g) for g in groups if g)

    rows.sort(key=lambda r: (-coverage(r), r["score"]))
    return rows[:k]
