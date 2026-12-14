"""anonymize: вырезает персональные данные до записи в knowledge/ и learning/ и до отправки во внешний сервис
(CLAUDE.md, раздел 3). Без модели, только правила: ru и uz (латиница и кириллица).

Что вырезается (метка в квадратных скобках вместо данных):
  [ПИНФЛ] 14 цифр; [КАРТА] 16 цифр; [ТЕЛЕФОН] узбекские номера; [EMAIL];
  [ДОКУМЕНТ] паспорт / ID-карта / удостоверение (2 буквы + 7 цифр); [ГОСНОМЕР] номер автомобиля;
  [АДРЕС] улица/махалля + дом/квартира; [ФИО] имя с отчеством (ru, «o‘g‘li/qizi»), инициалы, имя после
  слов «гражданин», «инспектор», «зовут», «fuqaro», «ismi» и т. п.

Правила намеренно осторожные: ссылки на нормы ([КоАП ст. 128^3 ч. 4]), суммы (440 000 сум), даты
не затрагиваются. Это фильтр, а не гарантия: при сомнении лучше вырезать лишнее.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

AP = r"['ʻʼ‘’`]"  # узбекский апостроф во всех вариантах
UP_RU = "А-ЯЁ"
LO_RU = "а-яё"
UP_UZC = "А-ЯЁЎҚҒҲ"
LO_UZC = "а-яёўқғҳ"
W_LAT = rf"[A-Z](?:[a-z]|{AP})+"
W_RU = rf"[{UP_UZC}][{LO_UZC}]+"
NAME = rf"(?:{W_RU}|{W_LAT})"

_RULES: list[tuple[str, re.Pattern]] = []


def _rule(kind: str, pattern: str, flags: int = 0) -> None:
    _RULES.append((kind, re.compile(pattern, flags)))


# порядок важен: длинные числа раньше коротких
_rule("EMAIL", r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_rule("КАРТА", r"(?<!\d)(?:\d{4}[ -]?){3}\d{4}(?!\d)")
_rule("ПИНФЛ", r"(?<!\d)\d{14}(?!\d)")
_rule("ТЕЛЕФОН", r"(?<![\w+])\+?998[\s\-()]*\d{2}[\s\-)]*\d{3}[\s\-]*\d{2}[\s\-]*\d{2}(?!\d)")
_rule("ТЕЛЕФОН", r"(?<![\d])\(?(?:9\d|33|50|55|77|88|20|71)\)?[\s\-]+\d{3}[\s\-]+\d{2}[\s\-]+\d{2}(?!\d)")
_rule("ДОКУМЕНТ", rf"(?<![\w])(?:[A-Z]{{2}}|[{UP_RU}]{{2}})\s?№?\s?\d{{7}}(?!\d)")
_rule("ГОСНОМЕР", r"(?<![\w])\d{2}\s?(?:[A-Z]\s?\d{3}\s?[A-Z]{2}|\d{3}\s?[A-Z]{3})(?![\w])")
# адреса: русские слова улицы + название + дом/квартира
_STREET_RU = r"(?:ул\.|улиц[аеыу]|пр-т|просп\.|проспект[аеу]?|переул(?:ок|ке|ка)|пер\.|проезд[аеу]?|массив[аеу]?|махалл[яиею]|мкр\.?|микрорайон[аеу]?|квартал[аеу]?|тупик[аеу]?)"
_HOUSE_RU = r"(?:,?\s*(?:д\.|дом[аеу]?)\s*\d+[\w/-]*)?(?:,?\s*(?:корп\.|корпус)\s*\d+)?(?:,?\s*(?:кв\.|квартир[аеыу])\s*\d+)?"
_rule("АДРЕС", rf"{_STREET_RU}\s+(?:им\.\s+)?{NAME}(?:\s+{NAME})?(?:\s*,?\s*\d+[\w/-]*)?{_HOUSE_RU}")
_rule("АДРЕС", rf"(?:д\.|дом)\s*\d+[\w/-]*,?\s*(?:кв\.|квартир[аеыу])\s*\d+")
# узбекские адреса: «Navoiy ko‘chasi, 5-uy, 12-xonadon», «Наврўз маҳалласи»
_STREET_UZ = rf"(?:ko{AP}?chasi|кўчаси|mahallasi|маҳалласи|massivi|массиви|tor\s+ko{AP}?chasi|берк\s+кўчаси|shoh\s+ko{AP}?chasi)"
_HOUSE_UZ = r"(?:,?\s*\d+\s*-?\s*(?:uy|уй)\b)?(?:,?\s*\d+\s*-?\s*(?:xonadon|хонадон)\b)?"
_rule("АДРЕС", rf"{NAME}(?:\s+{NAME})?\s+{_STREET_UZ}{_HOUSE_UZ}")
_rule("АДРЕС", r"\d+\s*-?\s*(?:uy|уй),?\s*\d+\s*-?\s*(?:xonadon|хонадон)\b")
# ФИО
_PATR_RU = rf"[{UP_RU}][{LO_RU}]+(?:ович|евич|ьич|овна|евна|ична|инична)"
_PATR_LAT = r"[A-Z][a-z]+(?:ovich|evich|ovna|evna)"
_UZ_SON = rf"(?:o{AP}?g{AP}?li|qizi|ўғли|қизи|угли|кизи)"
_rule("ФИО", rf"(?:{W_RU}\s+)?{W_RU}\s+{_PATR_RU}(?:\s+{W_RU})?")
_rule("ФИО", rf"(?:{W_LAT}\s+)?{W_LAT}\s+{_PATR_LAT}")
_rule("ФИО", rf"(?:{NAME}\s+)?{NAME}\s+{NAME}\s+{_UZ_SON}")
_rule("ФИО", rf"(?<![\w.])[{UP_RU}]\.\s?[{UP_RU}]\.\s?[{UP_RU}][{LO_RU}]+")
_rule("ФИО", rf"[{UP_RU}][{LO_RU}]+\s+[{UP_RU}]\.\s?[{UP_RU}]\.(?![\w])")
_rule("ФИО", r"(?<![\w.])[A-Z]\.\s?[A-Z]\.\s?[A-Z][a-z]+")
_rule("ФИО", r"[A-Z][a-z]+\s+[A-Z]\.\s?[A-Z]\.(?![\w])")
# узбекская латиница: фамилия на -ov/-ova/-yev/-yeva + имя (или наоборот)
_SURN_LAT = r"[A-Z][a-z]+(?:ov|ova|yev|yeva|ev|eva)"
_rule("ФИО", rf"{_SURN_LAT}\s+{W_LAT}|{W_LAT}\s+{_SURN_LAT}(?![a-z])")
# имя после слов-маркеров: «гражданин Каримов», «инспектор Алиев А.», «меня зовут Анвар», «fuqaro Karimov»
_MARK = (r"(?:гражданин[ау]?|гражданк[аеиу]|инспектор(?:а|ом|у)?|сотрудник(?:а|ом|у)?|следовател(?:ь|я|ем|ю)|"
         r"дознавател(?:ь|я|ем|ю)|адвокат(?:а|ом|у)?|потерпевш(?:ий|ая|его|ей)|свидетел(?:ь|я|ем|ю)|"
         r"зовут|по\s+имени|по\s+фамилии|фамили[яи]|ФИО|"
         r"fuqaro|фуқаро|inspektor|инспектори|ismi|исми|familiyasi|фамилияси|xodim|ходим)")
# после маркера не имя, а название государства или органа: «гражданин Республики Узбекистан»
_NOT_NAME = (rf"(?!(?:Республик|Узбекистан|Каракалпакстан|Государствен|Национальн|Верховн|Генеральн|Министерств|"
             rf"O{AP}?zbekiston|Ўзбекистон|Respublika|Республика|Qoraqalpog|Қорақалпоғ|Davlat|Давлат|Oliy|Олий)\w*)")
_rule("ФИО*", rf"\b(?i:{_MARK})\s*:?\s+{_NOT_NAME}(?:{NAME})(?:\s+{NAME}){{0,2}}(?:\s+[{UP_RU}A-Z]\.(?:\s?[{UP_RU}A-Z]\.)?)?")

LABEL = "[{}]"


@dataclass
class Result:
    text: str
    found: dict[str, int] = field(default_factory=dict)

    @property
    def changed(self) -> bool:
        return bool(self.found)

    def summary(self) -> str:
        return ", ".join(f"{k}: {v}" for k, v in self.found.items())


def anonymize(text: str) -> Result:
    """Заменяет персональные данные метками. Возвращает новый текст и что сколько раз найдено."""
    found: dict[str, int] = {}
    for kind, rx in _RULES:
        if kind.endswith("*"):
            # маркер оставляем, имя заменяем: «инспектор [ФИО]»
            def repl(m: re.Match, kind=kind.rstrip("*")) -> str:
                found[kind] = found.get(kind, 0) + 1
                mk = re.match(_MARK + r"\s*:?\s+", m.group(0), re.I)
                return (mk.group(0) if mk else "") + LABEL.format(kind)
        else:
            def repl(m: re.Match, kind=kind) -> str:
                found[kind] = found.get(kind, 0) + 1
                return LABEL.format(kind)
        text = rx.sub(repl, text)
    return Result(text, found)


def contains_pd(text: str) -> bool:
    return anonymize(text).changed


TEXT_EXT = {".md", ".txt", ".json", ".jsonl", ".yaml", ".yml", ".csv"}


def scrub_file(path: Path, *, fix: bool = True) -> dict[str, int]:
    """Проверяет (и при fix=True исправляет на месте) один текстовый файл."""
    try:
        text = path.read_text("utf-8")
    except (OSError, UnicodeDecodeError):
        return {}
    res = anonymize(text)
    if res.changed and fix:
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(res.text, "utf-8")
        tmp.replace(path)
    return res.found


def scrub_tree(root: Path, *, fix: bool = True, skip: tuple[str, ...] = ()) -> dict[str, dict[str, int]]:
    """Все текстовые файлы в папке: {путь: найдено}. skip: имена подпапок, которые не трогать."""
    out: dict[str, dict[str, int]] = {}
    if not root.exists():
        return out
    for p in sorted(root.rglob("*")):
        if not p.is_file() or p.suffix.lower() not in TEXT_EXT:
            continue
        if any(part in skip for part in p.relative_to(root).parts):
            continue
        found = scrub_file(p, fix=fix)
        if found:
            out[str(p)] = found
    return out
