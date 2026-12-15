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
    return Calc(_round(income * rate / 100), f"{income} × {rate}%", [cite, "NK 393:1"] if kind == "general" else [cite],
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
    return Calc(_round(total), f"{unpaid} × {days} дн. × ставка/300 %", ["NK 110:3", "NK 110:11", "NK 110:12"], warnings)
