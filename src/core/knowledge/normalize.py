"""Нормализация текста для поиска: регистр, ё, апострофы, узбекская кириллица → латиница, стемминг."""
from __future__ import annotations

import re

APOSTROPHES = "ʻʼ'’‘`´"
UZ_CYR2LAT = {
    "ў": "o'", "қ": "q", "ғ": "g'", "ҳ": "h", "ш": "sh", "ч": "ch", "ё": "yo", "ю": "yu", "я": "ya",
    "ц": "ts", "ж": "j", "х": "x", "щ": "sh", "ъ": "'", "ь": "", "э": "e", "й": "y",
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "з": "z", "и": "i", "к": "k",
    "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
    "ф": "f", "ы": "i",
}
UZ_MARKERS = set("ўқғҳ")
WORD_RE = re.compile(r"[0-9a-zа-яё'^]+")

try:  # Snowball из PyPI (чистый Python); без него работаем на обрезке окончаний
    import snowballstemmer
    _RU = snowballstemmer.stemmer("russian")
except Exception:  # pragma: no cover
    _RU = None

_RU_SUFFIXES = sorted("ами ями ого его ому ему ыми ими ией ией ах ях ов ев ей ой ий ый ая яя ое ее ую юю ом ем ам ям а я о е ы и у ю ь".split(), key=len, reverse=True)


def is_uz_cyrillic(text: str) -> bool:
    return any(ch in UZ_MARKERS for ch in text.lower())


def uz_cyr_to_lat(text: str) -> str:
    return "".join(UZ_CYR2LAT.get(ch, ch) for ch in text.lower())


def _stem_ru(word: str) -> str:
    if _RU:
        return _RU.stemWord(word)
    for s in _RU_SUFFIXES:
        if word.endswith(s) and len(word) - len(s) >= 3:
            return word[: -len(s)]
    return word


def normalize(text: str, language: str = "ru") -> str:
    t = text.lower().replace("ё", "е")
    for a in APOSTROPHES:
        t = t.replace(a, "'")
    if language.startswith("uz"):
        t = uz_cyr_to_lat(t)  # узбекский храним в латинице: запрос любой графикой найдёт текст
        t = t.replace("o'", "o_").replace("g'", "g_")  # o' и g' это буквы, а не апостроф
    words = WORD_RE.findall(t)
    if language == "ru":
        words = [_stem_ru(w) if not w.isdigit() else w for w in words]
    else:
        words = [w.strip("'") for w in words]
    return " ".join(w for w in words if w)


def detect_language(text: str) -> str:
    if is_uz_cyrillic(text):
        return "uz"
    if re.search(r"[a-z]", text.lower()) and not re.search(r"[а-я]", text.lower()):
        if re.search(r"(o['ʻ’]|g['ʻ’]|\bva\b|\bmi\b|moddа|\bqanday\b|nima)", text.lower()):
            return "uz"
        return "en"
    return "ru"


def normalize_quote(text: str) -> str:
    """Для сверки цитат: только пробелы, регистр, кавычки и апострофы."""
    t = text.lower().replace("ё", "е")
    for a in APOSTROPHES:
        t = t.replace(a, "'")
    t = re.sub(r"[«»\"“”„]", "", t)
    return re.sub(r"\s+", " ", t).strip(" .;,")
