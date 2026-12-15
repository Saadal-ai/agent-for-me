"""Налоги бизнеса кодом (финансовый агент, решение владельца 15.12.2026: «бизнес и личные вместе»).

Налог с оборота (НК гл. 66), НДС (разд. VI), налог на прибыль (гл. 47), социальный налог (гл. 58).
Ставки взяты из НК в базе; тест tests/test_business_tax.py сверяет их с текстом нормы.
Ставки категорий, которые зависят от фактов, которых код не видит (отрасль, льготы), передаются явно,
а всё, что код не проверяет, возвращается предупреждением [?].
"""
from __future__ import annotations

from .personal_tax import Calc, _round

TURNOVER_THRESHOLD = 1_000_000_000  # НК ст. 461 ч. 1 п. 1 и 2 (в базе ч. 2 и 3): один миллиард сумов

# НК ст. 467 ч. 1 (в базе ч. 2, таблица)
TURNOVER_RATES = {
    "general": (4, "п. 1"),
    "retail_city": (4, "п. 2.1"), "retail_other": (2, "п. 2.1"), "retail_remote": (1, "п. 2.1"),
    "ip_selfemployed": (1, "п. 5"),
}
# НК ст. 337 ч. 1 (в базе ч. 2, таблица)
PROFIT_RATES = {"general": (15, "п. 12"), "bank": (20, "п. 1"), "mobile_polyethylene": (20, "п. 2"),
                "dividends": (5, "п. 11"), "markets": (20, "п. 7")}
VAT_RATE = 12  # НК ст. 258 ч. 1
SOCIAL_RATES = {"general": (12, "п. 1"), "budget": (25, "п. 2")}  # НК ст. 405 ч. 1 (в базе ч. 2)


def _sp(n: int) -> str:
    return f"{n:,}".replace(",", " ")


def turnover_tax(turnover: int, *, category: str = "general", year_income: int | None = None) -> Calc:
    """Налог с оборота за месяц (отчётный период: месяц, НК ст. 469)."""
    rate, item = TURNOVER_RATES[category]
    cites = [f"NK 467:2 ({item})", "NK 470:4", "NK 470:7"]
    warn = []
    # Таблица ставок (ч. 1 ст. 467) в редакции ЗРУ-1108 от 25.12.2025, в силе с 01.01.2026 (комментарий LexUz);
    # утратившие силу «части вторая — четвертая» это прежние части после таблицы, в базе их уже нет.
    if year_income is not None and year_income > TURNOVER_THRESHOLD:
        cites += ["NK 461:2", "NK 462:7"]
        warn.append(f"Доход за год {_sp(year_income)} сум больше 1 млрд: со дня превышения уплачиваются НДС и налог "
                    "на прибыль вместо налога с оборота.")
    warn.append("Отчётность и уплата: до 15 числа следующего месяца, годовая до 15 февраля.")
    return Calc(_round(turnover * rate / 100), f"{turnover} × {rate}%", cites, warn)


def vat(sales_base: int, input_vat: int = 0) -> Calc:
    """НДС к уплате за месяц: 12% от базы без НДС минус зачёт входящего НДС."""
    out = sales_base * VAT_RATE / 100
    pay = _round(out - input_vat)
    cites = ["NK 258:1", "NK 265:1", "NK 272:1", "NK 273:1", "NK 273:2"]
    warn = ["[?] Зачёт входящего НДС только по правилам НК ст. 266–267 (счета-фактуры, суммы, не подлежащие зачёту): "
            "код их не проверяет.", "Отчётность и уплата: до 20 числа следующего месяца."]
    if pay < 0:
        cites.append("NK 272:3")
        warn.append("Сумма отрицательная: право на возмещение (НК ст. 274).")
    return Calc(pay, f"{sales_base} × {VAT_RATE}% − {input_vat}", cites, warn)


def vat_from_gross(gross: int) -> Calc:
    """Выделить НДС из суммы с НДС: gross × 12 / 112."""
    return Calc(_round(gross * VAT_RATE / (100 + VAT_RATE)), f"{gross} × {VAT_RATE}/{100 + VAT_RATE}",
                ["NK 258:1", "NK 248:1"], ["Арифметика выделения налога из цены; база по НК ст. 248 без НДС."])


def profit_tax(profit: int, *, category: str = "general") -> Calc:
    rate, item = PROFIT_RATES[category]
    cites = [f"NK 337:2 ({item})", "NK 339:6", "NK 339:7", "NK 340:1"]
    warn = ["[?] Налогооблагаемая прибыль (доходы минус вычеты по правилам НК) берётся как ввод: код её не считает.",
            "Отчётный период квартал: отчётность до 20 числа месяца после квартала, годовая до 1 марта; "
            "при доходе за прошлый год больше 20 млрд сумов ежемесячные авансы до 23 числа (НК ст. 340 ч. 2)."]
    if profit < 0:
        raise ValueError("убыток: налога на прибыль нет")
    return Calc(_round(profit * rate / 100), f"{profit} × {rate}%", cites, warn)


def social_tax(payroll: int, *, category: str = "general") -> Calc:
    rate, item = SOCIAL_RATES[category]
    return Calc(_round(payroll * rate / 100), f"{payroll} × {rate}%", [f"NK 405:2 ({item})", "NK 407:4", "NK 407:5"],
                ["[?] Пониженные ставки для отдельных категорий (НК ст. 405 ч. 2, ст. 408) код не проверяет.",
                 "Отчётность и уплата ежемесячно до 15 числа следующего месяца, годовая до 15 февраля."])
