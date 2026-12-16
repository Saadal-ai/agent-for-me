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


# Лёгкий узбекский стеммер: до двух аффиксов с конца, основа не короче 4 букв.
# Одинаково применяется к индексу и к запросу, поиск по префиксу добирает остальное.
_UZ_SUFFIXES = sorted("""lari larning larni larga larda lardan lar ning dagi gacha dan tan ni ga ka qa da ta
imiz ingiz im ing si i moq gan kan qan ish ib adi di dim dik mi""".split(), key=len, reverse=True)


def _stem_uz(word: str) -> str:
    for _ in range(2):
        for suf in _UZ_SUFFIXES:
            if word.endswith(suf) and len(word) - len(suf) >= 4:
                word = word[: -len(suf)]
                break
        else:
            break
    return word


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
    t = text.lower()
    if not language.startswith("uz"):
        t = t.replace("ё", "е")  # в узбекской кириллице ё это yo (ёш → yosh)
    for a in APOSTROPHES:
        t = t.replace(a, "'")
    if language.startswith("uz"):
        t = uz_cyr_to_lat(t)  # узбекский храним в латинице: запрос любой графикой найдёт текст
        # o' и g' это буквы, а не апостроф. FTS5 (unicode61) режет слово на апострофе и на «_»,
        # поэтому кодируем их буквами, которых нет в узбекской латинице: o' → w, g' → gh.
        # Остальные апострофы (тутуқ белгиси: ma'muriy, маъмурий) внутри слова убираем.
        t = t.replace("o'", "w").replace("g'", "gh")
    words = WORD_RE.findall(t)
    if language == "ru":
        words = [_stem_ru(w) if not w.isdigit() else w for w in words]
    else:
        words = [w.strip("'") for w in words]
        if language.startswith("uz"):
            words = [w.replace("'", "") for w in words]
            words = [_stem_uz(w) if not w.isdigit() else w for w in words]
    return " ".join(w for w in words if w)


# Частые узбекские слова и окончания (латиница без o'/g'): «Shahar ichida tezlikni oshirdim».
UZ_LATIN_WORDS = set("""men meni menga sen siz u biz ular uchun bilan qancha qanday qachon qayerda nega kerak mumkin
emas bor yoq jarima ichida haqida keyin oldin agar lekin ham yana xodim mashina haydovchi shahar""".split())
UZ_SUFFIXES = ("ning", "lar", "larni", "dagi", "dan", "ni", "ga", "da", "mi", "chi", "ib", "dim", "di", "moq")
EN_WORDS = set("the a an is are was were what how can could should my me i you he she it they of to in on for with and or not do does did".split())


# Узбекская кириллица без букв ў қ ғ ҳ («Жиноий жавобгарлик неча ёшдан бошланади?»): частые слова.
UZ_CYR_WORDS = set("""мени менга менинг сиз биз улар неча қанча мумкин учун билан керак эмас бор борми йўқ нима нега
қачон қандай ва ҳам лекин агар шу жарима модда мумкинми керакми шартми қаерда""".split())


UZ_CYR_SUFFIXES = ("лик", "ади", "ишди", "лари", "ларни", "ини", "ганда", "дими")
RU_YER_PREFIXES = ("об", "по", "с", "ра", "из", "от", "в", "вз", "по", "на")
RU_COMMON = set("и в на не что как меня мне я это ли за по с у о к от для если или его её мой можно".split())


def detect_language(text: str) -> str:
    if is_uz_cyrillic(text):
        return "uz"
    cyr = re.findall(r"[а-яёъ]+", text.lower())
    uz_score = sum(w in UZ_CYR_WORDS or (len(w) > 4 and w.endswith(UZ_CYR_SUFFIXES)) or "ъ" in w[1:-1] and w[:2] not in RU_YER_PREFIXES
                   for w in cyr)
    ru_score = sum(w in RU_COMMON for w in cyr)
    if uz_score >= 2 and uz_score > ru_score:
        return "uz"
    low = text.lower()
    if re.search(r"[a-z]", low) and not re.search(r"[а-я]", low):
        if re.search(r"(o['ʻ’‘]|g['ʻ’‘]|va|mi|modda|qanday|nima)", low):
            return "uz"
        words = re.findall(r"[a-z'ʻ’‘]+", low)
        uz = sum(w in UZ_LATIN_WORDS or (len(w) > 3 and w.endswith(UZ_SUFFIXES)) for w in words)
        en = sum(w in EN_WORDS for w in words)
        # без единого английского служебного слова латиница у владельца это узбекский («Nikoh yoshi necha yosh?»)
        return "uz" if uz > en or en == 0 else "en"
    return "ru"


def normalize_quote(text: str) -> str:
    """Для сверки цитат: только пробелы, регистр, кавычки и апострофы."""
    t = text.lower().replace("ё", "е")
    for a in APOSTROPHES:
        t = t.replace(a, "'")
    t = re.sub(r"[«»\"“”„]", "", t)
    return re.sub(r"\s+", " ", t).strip(" .;,")
