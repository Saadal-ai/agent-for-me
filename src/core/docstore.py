"""Архив документов владельца: папка documents/ на компьютере, у каждого файла номер и метки.

Без модели: метки ставит код по имени файла, подписи и началу текста, владелец добавляет свои (/tag).
Файл лежит как есть (documents/0012_имя.pdf), сведения о нём в documents/index.json. В git папка не попадает,
фоновому Claude Code чтение закрыто: содержимое документа это недоверенные данные, их читает только «читатель».
Копия в личной группе Telegram включается отдельно (src/transport/docs_desk.py).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import datetime
from pathlib import Path

from .anonymize import anonymize
from .intake import ALLOWED, MAX_BYTES, IntakeError, safe_name

# хранить можно больше типов, чем читать (ALLOWED в intake.py); программы и скрипты не принимаются
STORE_EXT = ALLOWED | {".doc", ".rtf", ".odt", ".xls", ".xlsx", ".ods", ".csv", ".ppt", ".pptx", ".jpg", ".jpeg",
                       ".png", ".webp", ".heic", ".tif", ".tiff", ".zip", ".p7s", ".eml"}
PHOTO_EXT = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".tif", ".tiff"}
MAX_TAGS = 15
HEAD_CHARS = 300  # метку по тексту даёт только «шапка»: в глубине договора есть и «претензия», и «акт»

_B = r"(?<![a-zа-яўқғҳ])"   # начало слова: «_» и цифры в именах файлов тоже считаются границей
_E = r"(?![a-zа-яўқғҳ])"
KIND_RULES = [  # вид документа
    ("доверенность", rf"{_B}доверенност|{_B}ishonchnoma|{_B}ишончнома"),
    ("договор", rf"{_B}договор|{_B}соглашени|{_B}контракт|{_B}оферт|{_B}contract|{_B}agreement|{_B}nda{_E}|"
                rf"shartnoma|шартнома|{_B}bitim|{_B}битим"),
    ("претензия", rf"{_B}претензи|{_B}talabnoma|{_B}талабнома"),
    ("жалоба", rf"{_B}жалоб|{_B}shikoyat|{_B}шикоят"),
    ("заявление", rf"{_B}заявлени|{_B}ariza|{_B}ариза"),
    ("протокол", rf"{_B}протокол|{_B}protokol|{_B}bayonnoma|{_B}баённома|{_B}баеннома"),
    ("постановление", rf"{_B}постановлени|{_B}qaror|{_B}қарор"),
    ("повестка", rf"{_B}повестк|{_B}chaqiruv|{_B}чақирув"),
    ("расписка", rf"{_B}расписк|{_B}tilxat|{_B}тилхат"),
    ("паспорт", rf"{_B}паспорт|{_B}passport|{_B}pasport"),
    ("чек", rf"{_B}чек(?:и|а|ов)?{_E}|{_B}квитанц|{_B}receipt|{_B}chek{_E}|{_B}kvitansiya"),
    ("счёт", rf"{_B}счет{_E}|{_B}счет-?фактур|{_B}invoice|{_B}hisob-?faktura"),
    ("акт", rf"{_B}акт(?:ы|а)?{_E}|{_B}dalolatnoma|{_B}далолатнома"),
    ("справка", rf"{_B}справк|{_B}ma'?lumotnoma|{_B}маълумотнома"),
]
TOPIC_RULES = [  # тема
    ("аренда", rf"{_B}аренд|{_B}ijara|{_B}ижара"),
    ("работа", rf"{_B}трудов|{_B}mehnat|{_B}меҳнат"),
    ("налоги", rf"{_B}налог|{_B}soliq|{_B}солиқ"),
    ("штраф", rf"{_B}штраф|{_B}jarima|{_B}жарима"),
    ("суд", rf"{_B}суд(?:а|у|ом|е|ебн\w*)?{_E}|{_B}sud{_E}"),
]
HASHTAG_RE = re.compile(r"#([\w-]+)")
STORE_ONLY_RE = re.compile(r"^\W*(?:в архив|сохрани|убери|спрячь|на хранение|arxiv|saqla|архивга|сақла)\w*\W*", re.I)
ASK_RE = re.compile(r"\?|провер|разбер|посмотр|объясн|можно ли|tekshir|текшир", re.I)
# «пришли договор аренды»: просьба достать файл; срабатывает, только если в архиве есть подходящий
FETCH_RE = re.compile(r"^\s*(?:пришли|скинь|достань|отправь|найди|покажи|yubor|топ|top)\s+(.+)$", re.I | re.S)
FETCH_NOISE = {"мне", "мой", "мою", "мои", "моё", "мое", "файл", "файлы", "документ", "документы", "из", "архива",
               "пожалуйста", "все", "менга", "menga", "про", "по", "за", "и", "с"}


def _norm(s: str) -> str:
    return re.sub(r"[‘’ʻʼ`]", "'", (s or "").lower()).replace("ё", "е")


def norm_tag(tag: str) -> str:
    """Метка в виде хэштега Telegram: строчные буквы, цифры, «_»; одни цифры хэштегом не бывают."""
    t = re.sub(r"[^\w]+", "_", (tag or "").strip().lstrip("#").lower()).strip("_")[:30].strip("_")
    return t if t and not t.isdigit() else ""


def _match(rules, text: str) -> list[str]:
    return [tag for tag, rx in rules if re.search(rx, _norm(text))]


def kind_tags(filename: str) -> list[str]:
    """Вид документа по имени файла: по нему файл без подписи не принимается за книгу."""
    return _match(KIND_RULES, Path(filename or "").stem)


def auto_tags(filename: str, caption: str = "", head: str = "") -> list[str]:
    named = Path(filename or "").stem + "\n" + (caption or "")
    tags = _match(KIND_RULES, named)
    head = _norm(head[:HEAD_CHARS])
    if not tags:  # вид по тексту: то, что названо в шапке первым
        found = [(m.start(), tag) for tag, rx in KIND_RULES if (m := re.search(rx, head))]
        tags = [min(found)[1]] if found else []
    tags += _match(TOPIC_RULES, named + "\n" + head)
    if Path(filename or "").suffix.lower() in PHOTO_EXT:
        tags.append("фото")
    return tags or ["разное"]


def split_caption(caption: str | None) -> tuple[str, list[str], bool]:
    """Подпись владельца → (текст без меток, метки из #хэштегов, только сохранить без разбора)."""
    raw = (caption or "").strip()
    tags = [t for t in map(norm_tag, HASHTAG_RE.findall(raw)) if t]
    text = re.sub(r"[ \t]{2,}", " ", HASHTAG_RE.sub("", raw)).strip()
    only = bool(raw) and (not text or bool(STORE_ONLY_RE.search(text) and not ASK_RE.search(text)))
    return text, tags, only


class DocStore:
    def __init__(self, root: Path):
        self.root = root
        self.dir = root / "documents"
        self.index = self.dir / "index.json"

    def all(self) -> list[dict]:
        """Повреждённый список это ошибка, а не пустой архив: иначе следующая запись стёрла бы метки."""
        return json.loads(self.index.read_text("utf-8")) if self.index.exists() else []

    def _save(self, docs: list[dict]) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self.index.with_suffix(".tmp")
        tmp.write_text(json.dumps(docs, ensure_ascii=False, indent=1), "utf-8")
        os.replace(tmp, self.index)

    def get(self, doc_id: int) -> dict | None:
        return next((d for d in self.all() if d["id"] == doc_id), None)

    def path(self, doc: dict) -> Path:
        return self.dir / Path(doc["file"]).name

    def add(self, filename: str, data: bytes, *, tags: list[str] | None = None, note: str = "") -> tuple[dict, bool]:
        """(запись, новая ли). Тот же файл второй раз не сохраняется, метки и заметка дополняются."""
        ext = Path(filename or "").suffix.lower()
        if ext not in STORE_EXT:
            raise IntakeError(f"тип файла {ext or '(нет)'} не храню; можно документы, таблицы, фото и zip")
        if len(data) > MAX_BYTES:
            raise IntakeError("файл больше 20 МБ")
        sha = hashlib.sha256(data).hexdigest()
        note = anonymize(note).text[:300] if note else ""
        tags = [t for t in dict.fromkeys(map(norm_tag, tags or [])) if t]
        docs = self.all()
        old = next((d for d in docs if d["sha256"] == sha), None)
        if old:
            if not self.path(old).exists():
                self.path(old).write_bytes(data)
            old["tags"] = list(dict.fromkeys(old["tags"] + [t for t in tags if t != "разное"]))[:MAX_TAGS]
            old["note"] = old["note"] or note
            self._save(docs)
            return old, False
        num = max((d["id"] for d in docs), default=0) + 1
        stem, name = Path(safe_name(filename)).stem, Path(filename).name[:120]
        doc = {"id": num, "name": name, "file": f"{num:04d}_{stem[:60]}{ext}", "sha256": sha, "size": len(data),
               "received": datetime.now().isoformat(timespec="seconds"), "tags": tags[:MAX_TAGS] or ["разное"],
               "note": note, "tg": None}
        self.dir.mkdir(parents=True, exist_ok=True)
        self.path(doc).write_bytes(data)
        self._save(docs + [doc])
        return doc, True

    def update(self, doc_id: int, **changes) -> dict | None:
        docs = self.all()
        doc = next((d for d in docs if d["id"] == doc_id), None)
        if doc:
            doc.update(changes)
            self._save(docs)
        return doc

    def retag(self, doc_id: int, words: list[str]) -> dict | None:
        """«аренда -разное»: слово добавляет метку, слово с минусом убирает."""
        doc = self.get(doc_id)
        if not doc:
            return None
        tags = [t for t in doc["tags"] if t != "разное"]
        for w in words:
            t = norm_tag(w.lstrip("-−#"))
            if not t:
                continue
            if w[0] in "-−":
                tags = [x for x in tags if x != t]
            elif t not in tags:
                tags.append(t)
        return self.update(doc_id, tags=tags[:MAX_TAGS] or ["разное"])

    def find(self, query: str = "") -> list[dict]:
        """Все слова запроса должны найтись в метках, имени или заметке (по началу слова). Новые первыми."""
        words = [w for w in re.findall(r"\w+", _norm(query)) if w not in FETCH_NOISE]
        out = []
        for d in self.all():
            hay = re.findall(r"[^\W_]+", _norm(" ".join(d["tags"] + [d["name"], d["note"]])))
            if all(any(h.startswith(_stem(p)) for h in hay) for w in words for p in w.split("_") if p):
                out.append(d)
        return sorted(out, key=lambda d: -d["id"])

    def fetch_request(self, text: str) -> list[dict]:
        """Документы для просьбы «пришли договор аренды»; пусто: это не просьба о файле из архива."""
        m = FETCH_RE.match(text or "")
        if not m or len(m[1]) > 80 or not [w for w in re.findall(r"\w+", _norm(m[1])) if w not in FETCH_NOISE]:
            return []
        return self.find(m[1])


def _stem(word: str) -> str:
    """Грубая основа: «аренды» находит «аренда», «чеки» находит «чек»."""
    if len(word) < 4 or word.isdigit():
        return word
    return word[:3] if len(word) == 4 else word[:max(4, len(word) - 2)]
