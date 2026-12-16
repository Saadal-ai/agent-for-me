"""Расчёты личных налогов кодом (PLATFORM.md, раздел 8: «все числа считает код»). Модель объясняет и ссылается.

Каждая функция возвращает сумму и список норм [НК ст. N ч. M], на которых держится расчёт,
и предупреждения [?] для всего, что задаёт не закон, а ввод пользователя или непроверенный справочник.
Значения ставок взяты из Налогового кодекса в базе (тест сверяет их с текстом нормы).
"""
from __future__ import annotations

import csv
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

REFI_CSV = Path("knowledge/reference/cbu_refinancing.csv")

# НК ст. 381: резиденты
NDFL_RESIDENT = {"general": (12, "NK 381:1"), "dividends_interest": (5, "NK 381:2")}
# НК ст. 422 ч. 2 (таблица), налог на имущество физических лиц, %
PROPERTY_MIN_BASE = 42_000_000  # НК ст. 420 ч. 3: база не ниже 42 млн сумов (жильё, машино-место, иные строения)


@dataclass
class Calc:
    amount: int
    formula: str
    cites: list[str]
    warnings: list[str] = field(default_factory=list)
    schedule: list[tuple[str, int]] = field(default_factory=list)


def _round(x: float) -> int:
    return int(round(x))


def ndfl(income: int, *, kind: str = "general") -> Calc:
    """НДФЛ резидента. kind: general (12%) или dividends_interest (5%)."""
    if income < 0:
        raise ValueError("доход не может быть отрицательным")
    rate, cite = NDFL_RESIDENT[kind]
    return Calc(_round(income * rate / 100), f"{income} × {rate}%", [cite, "NK 388:4", "NK 390:1"] if kind == "general" else [cite],
                ["[?] Не учтены освобождения (НК ст. 378) и вычеты (НК ст. 380): проверьте, не относится ли доход к ним.",
                 "[?] Ставки для нерезидентов другие (НК ст. 382)."])


def property_rate(area_m2: float, *, in_city: bool, business: bool) -> tuple[float, str]:
    if business:
        return 1.5, "NK 422:2 (п. 4)"
    if area_m2 <= 200:
        return 0.36, "NK 422:2 (п. 1)"
    if not in_city:
        return 0.48, "NK 422:2 (п. 3)"
    return (0.48, "NK 422:2 (п. 2)") if area_m2 <= 500 else (0.64, "NK 422:2 (п. 2)")


def property_tax(cadastral_value: int, area_m2: float, *, in_city: bool = True, business: bool = False,
                 months: int = 12, coefficient: float = 1.0) -> Calc:
    """Налог на имущество физлиц за год: база × ставка × коэффициент × месяцы/12; оплата двумя частями."""
    if not 0 < months <= 12:
        raise ValueError("месяцев владения от 1 до 12")
    if not 0.7 <= coefficient <= 1.3:
        raise ValueError("коэффициент области от 0,7 до 1,3 (НК ст. 422 ч. 4)")
    warnings = []
    base = cadastral_value
    cites = ["NK 420:1"]
    if not business and cadastral_value < PROPERTY_MIN_BASE:
        base = PROPERTY_MIN_BASE
        cites.append("NK 420:3")
        warnings.append("Кадастровая стоимость ниже минимума: база взята 42 000 000 сумов.")
    rate, rcite = property_rate(area_m2, in_city=in_city, business=business)
    cites.append(rcite)
    if coefficient != 1.0:
        cites.append("NK 422:4")
    else:
        warnings.append("[?] Коэффициент области (0,7–1,3, НК ст. 422 ч. 4) взят 1,0: уточните решение Кенгаша.")
    if months != 12:
        cites.append("NK 423:7")
    amount = _round(base * rate / 100 * coefficient * months / 12)
    half = amount // 2
    cites.append("NK 423:13")
    warnings.append("Налог исчисляет налоговая и присылает извещение до 1 марта (НК ст. 423 ч. 12); расчёт для сверки.")
    return Calc(amount, f"{base} × {rate}% × {coefficient} × {months}/12", cites, warnings,
                [("до 15 апреля", half), ("до 15 октября", amount - half)])


def _refi_rows(path: Path):
    with open(path, encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            d, m, y = r["valid_from"].split(".")
            yield float(r["value_percent"]), date(int(y), int(m), int(d)), r


def penya(unpaid: int, due: date, paid: date, *, path: Path = REFI_CSV) -> Calc:
    """Пеня: недоимка × дни просрочки × (ставка рефинансирования / 300) %. Дни: со следующего дня после срока."""
    if paid <= due:
        return Calc(0, "просрочки нет", ["NK 110:3"])
    rows = sorted(_refi_rows(path), key=lambda x: x[1])
    total = 0.0
    warnings = []
    day = due.toordinal() + 1
    end = paid.toordinal()  # день уплаты включён: уплата 11-го при сроке 10-го это один день просрочки [?]
    days = end - day + 1
    for o in range(day, end + 1):
        dd = date.fromordinal(o)
        cur = [r for r in rows if r[1] <= dd]
        if not cur:
            raise ValueError(f"нет ставки рефинансирования на {dd:%d.%m.%Y} в {path}")
        rate, _, meta = cur[-1]
        if meta["verified"].strip().lower() != "true":
            msg = f"[?] Ставка {rate}% с {meta['valid_from']} не сверена с актом ЦБ ({meta['source_url']})."
            if msg not in warnings:
                warnings.append(msg)
        total += unpaid * rate / 300 / 100
    warnings.append("[?] Включать ли день уплаты в просрочку, в НК прямо не сказано; здесь включён (оценка сверху).")
    amount = _round(total)
    if amount > unpaid:
        # ЗРУ-1205 от 11.12.2026 (ст. 3 п. 7) дополнил НК ст. 110 ч. 12: пеня не больше неуплаченной суммы налога.
        # В тексте базы этого ещё нет (knowledge/reference/pending_changes.yaml).
        warnings.append(f"Пеня ограничена суммой недоимки {unpaid}: ЗРУ-1205 от 11.12.2026 дополнил НК ст. 110 ч. 12 "
                        "(в базе старая редакция; дата вступления: со дня опубликования) [?].")
        amount = unpaid
    return Calc(amount, f"{unpaid} × {days} дн. × ставка/300 %", ["NK 110:3", "NK 110:11", "NK 110:12"], warnings)


# НК ст. 437 ч. 1 (в базе ч. 2, таблица): базовые ставки земельного налога с физлиц, сумов за 1 кв. м
LAND_BASE_RATES = {
    "tashkent_1": 1856, "tashkent_2": 1574, "tashkent_3": 1290, "tashkent_4": 1014, "tashkent_5": 725,
    "karakalpakstan": 377, "andijan": 463, "bukhara": 377, "jizzakh": 377, "kashkadarya": 377, "navoi": 377,
    "namangan": 463, "samarkand": 463, "surkhandarya": 353, "syrdarya": 297, "tashkent_region": 392,
    "fergana": 392, "khorezm": 377,
}


def land_tax(area_m2: float, region: str, *, coefficient: float = 1.0, months: int = 12,
             triple: bool = False) -> Calc:
    """Земельный налог с физлица (земли несельхозназначения): площадь × базовая ставка × местный коэффициент."""
    if region not in LAND_BASE_RATES:
        raise ValueError("регион: " + ", ".join(LAND_BASE_RATES))
    if not 0 < months <= 12:
        raise ValueError("месяцев от 1 до 12")
    rate = LAND_BASE_RATES[region]
    cites = ["NK 435:1", "NK 437:2"]
    warns = []
    if coefficient != 1.0:
        cites += ["NK 437:4", "NK 437:5"]
    else:
        warns.append("[?] Конкретная ставка = базовая × коэффициенты Кенгашей (области 0,5–2,0; район или махалля "
                     "0,7–3,0, НК ст. 437 ч. 2): взят 1,0, уточните в платёжном извещении или в налоговой.")
    mult = 3 if triple else 1
    if triple:
        cites.append("NK 437:12")
        warns.append("Тройной размер: приусадебная часть не засеяна и не благоустроена (или участок без документов, "
                     "НК ст. 437 ч. 13).")
    if months != 12:
        cites.append("NK 440:1")
    amount = _round(area_m2 * rate * coefficient * mult * months / 12)
    half = amount // 2
    cites.append("NK 440:4")
    warns.append("Налог исчисляет налоговая, извещение до 1 марта (НК ст. 439 ч. 2); льготы по НК ст. 436 не учтены [?]. "
                 "Участок под бизнес или сданное в аренду жильё: ставки юрлиц (НК ст. 437 ч. 10).")
    return Calc(amount, f"{area_m2} м² × {rate} × {coefficient}" + (" × 3" if triple else "") + f" × {months}/12",
                cites, warns, [("до 15 апреля", half), ("до 15 октября", amount - half)])
