"""Налоги бизнеса кодом (финансовый агент, решение владельца 15.12.2026: «бизнес и личные вместе»).

Налог с оборота (НК гл. 66), НДС (разд. VI), налог на прибыль (гл. 47), социальный налог (гл. 58).
Ставки взяты из НК в базе; тест tests/test_business_tax.py сверяет их с текстом нормы.
Ставки категорий, которые зависят от фактов, которых код не видит (отрасль, льготы), передаются явно,
а всё, что код не проверяет, возвращается предупреждением [?].
"""
from __future__ import annotations

from datetime import date

from .brv import brv_on
from .personal_tax import NEW_LAW, Calc, _round, by_year, tax_year

TURNOVER_THRESHOLD = 1_000_000_000  # НК ст. 461 ч. 1 п. 1 и 2 (в базе ч. 2 и 3) до 01.06.2026: один миллиард сумов
THRESHOLD_BRV = 12_000  # с 01.06.2026 (ЗРУ-1216): 12 000 БРВ, БРВ на 1 января года, в течение года не пересчитывается


def turnover_threshold(year: int) -> int:
    """Предел дохода для налога с оборота: до 2026 года 1 млрд, дальше 12 000 БРВ на 1 января.
    Новое правило действует на отношения с 01.06.2026; для превышения 1 млрд до июня 2026 года см. предупреждение."""
    return TURNOVER_THRESHOLD if year < 2026 else THRESHOLD_BRV * brv_on(date(year, 1, 1)).value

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


def turnover_tax(turnover: int, *, category: str = "general", year_income: int | None = None,
                 year: int | None = None) -> Calc:
    """Налог с оборота за месяц (отчётный период: месяц, НК ст. 469)."""
    rate, item = TURNOVER_RATES[category]
    cites = [f"NK 467:2 ({item})", "NK 470:4", "NK 470:7"]
    warn = []
    # Таблица ставок (ч. 1 ст. 467) в редакции ЗРУ-1108 от 25.12.2025, в силе с 01.01.2026 (комментарий LexUz);
    # утратившие силу «части вторая — четвертая» это прежние части после таблицы, в базе их уже нет.
    year = tax_year(year)
    limit = turnover_threshold(year)
    if year_income is not None and year_income > limit:
        cites += ["NK 461:2 ред. 01.06.2026 (uz)", "NK 462:7 ред. 01.06.2026 (uz)"]
        warn.append(f"Доход за год {_sp(year_income)} сум больше {_sp(limit)} (12 000 БРВ на 1 января {year}): со дня превышения "
                    "уплачиваются НДС и налог на прибыль вместо налога с оборота.")
    elif year_income is not None and year_income > TURNOVER_THRESHOLD:
        cites += ["NK 461:2 ред. 01.06.2026 (uz)", "NK 461:20 ред. 01.06.2026 (uz)"]
        warn.append(f"Предел теперь 12 000 БРВ, за {year} год {_sp(limit)} сум ({NEW_LAW}, на отношения с 01.06.2026), прежний 1 млрд не действует."
                    + (" [?] Если доход перешёл 1 млрд до 01.06.2026, тогда действовал прежний предел (НК ст. 462 ч. 7): "
                       "как вернуться на налог с оборота, уточните в налоговой." if year == 2026 else ""))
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


def profit_tax(profit: int, *, category: str = "general", year: int | None = None) -> Calc:
    if category == "markets" and tax_year(year) > 2026:
        raise ValueError(f"особой ставки для рынков с 2027 года нет ({NEW_LAW}): считайте category general")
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
                ["[?] Пониженные ставки для отдельных категорий (НК ст. 405 ч. 2 п. 3–4 и ч. 3) и особый порядок для ИП и других физлиц (ст. 408) код не проверяет.",
                 "Отчётность и уплата ежемесячно до 15 числа следующего месяца, годовая до 15 февраля."])


# НК ст. 412 ч. 1 п. 1 (в базе ч. 5–7): минимальная стоимость 1 кв. м для базы налога на имущество юрлиц
LEGAL_PROPERTY_MIN = {2026: {"tashkent": (3_530_000, "NK 412:5"), "center": (2_350_000, "NK 412:6"), "other": (1_390_000, "NK 412:7")},
                      2027: {"tashkent": (3_740_000, "NK 412:5"), "center": (2_490_000, "NK 412:6"), "other": (1_475_000, "NK 412:7")}}
LEGAL_PROPERTY_RATES = {"general": (1.5, "NK 415:1"), "unfinished": (3, "NK 415:2"), "infrastructure": (0.7, "NK 415:3")}
INFRASTRUCTURE_RATE_2027 = 0.74
MONTHS = ["январь", "февраль", "март", "апрель", "май", "июнь", "июль", "август", "сентябрь", "октябрь", "ноябрь", "декабрь"]


def legal_property_tax(avg_residual_value: int, area_m2: float = 0, *, location: str = "tashkent",
                       kind: str = "general", turnover_payer: bool = False, min_coef: float = 1.0,
                       year: int | None = None) -> Calc:
    """Налог на имущество юрлиц за год и авансовые платежи (НК ст. 412, 415, 417)."""
    if not 0.5 <= min_coef <= 1.0:
        raise ValueError("понижающий коэффициент к минимальной стоимости от 0,5 до 1 (НК ст. 412)")
    rate, rcite = LEGAL_PROPERTY_RATES[kind]
    minimums, _, warn = by_year(LEGAL_PROPERTY_MIN, tax_year(year), "", "Минимальная стоимость 1 кв. м и ставка для инфраструктуры")
    ed = "" if minimums is LEGAL_PROPERTY_MIN[2026] else " ред. 01.01.2027 (uz)"
    if ed and kind == "infrastructure":
        rate, rcite = INFRASTRUCTURE_RATE_2027, rcite + ed
    base, cites = avg_residual_value, ["NK 412:2", rcite]
    if kind == "general" and area_m2 > 0:
        per_m2, mcite = minimums[location]
        mcite += ed
        minimum = _round(per_m2 * min_coef * area_m2)
        if avg_residual_value < minimum:
            base = minimum
            cites += ["NK 412:4", mcite]
            warn.append(f"Остаточная стоимость ниже минимума {_sp(minimum)} сум ({_sp(per_m2)} за 1 кв. м): "
                        "база взята по минимуму; можно сделать независимую оценку (НК ст. 412).")
    elif kind == "general":
        warn.append("[?] Площадь не указана: минимальная стоимость 1 кв. м (НК ст. 412) не проверена.")
    amount = _round(base * rate / 100)
    if turnover_payer:
        q = amount // 4
        schedule = [(f"до 20 {m}", q) for m in ("марта", "июня", "сентября", "декабря")]
        schedule[-1] = (schedule[-1][0], amount - 3 * q)
        cites.append("NK 417:7")
    else:
        m = amount // 12
        schedule = [("до 20 января", m)] + [(f"до 10 числа, {MONTHS[i]}", m) for i in range(1, 12)]
        schedule[-1] = (schedule[-1][0], amount - 11 * m)
        cites.append("NK 417:8")
    cites += ["NK 417:2", "NK 417:5"]
    warn.append("Справка о сумме налога до 20 января, годовая отчётность до 1 марта следующего года.")
    warn.append("[?] Льготы и объекты без минимальной стоимости («определяются законодательством») код не проверяет.")
    return Calc(amount, f"{base} × {rate}%", cites, warn, schedule)


# НК ст. 429 ч. 1 (в базе ч. 2, таблица; русский текст неофициальный): базовые ставки земельного налога
# с юрлиц за земли несельскохозяйственного назначения, млн сум за 1 гектар.
LEGAL_LAND_RATES = {2026: {
    "tashkent_1": 319.0, "tashkent_2": 254.2, "tashkent_3": 196.6, "tashkent_4": 130.6, "tashkent_5": 65.9,
    "karakalpakstan": 41.2, "andijan": 51.8, "bukhara": 42.4, "jizzakh": 42.4, "kashkadarya": 42.4, "navoi": 42.4,
    "namangan": 51.8, "samarkand": 51.8, "surkhandarya": 37.7, "syrdarya": 31.8, "tashkent_region": 43.5,
    "fergana": 43.5, "khorezm": 42.4,
}, 2027: {
    "tashkent_1": 338.1, "tashkent_2": 269.4, "tashkent_3": 208.4, "tashkent_4": 138.4, "tashkent_5": 69.8,
    "karakalpakstan": 43.6, "andijan": 54.9, "bukhara": 44.9, "jizzakh": 44.9, "kashkadarya": 44.9, "navoi": 44.9,
    "namangan": 54.9, "samarkand": 54.9, "surkhandarya": 39.9, "syrdarya": 33.7, "tashkent_region": 46.1,
    "fergana": 46.1, "khorezm": 44.9,
}}
LEGAL_LAND_RATES_HA = LEGAL_LAND_RATES[2026]


def legal_land_tax(area_m2: float, region: str, *, coefficient: float = 1.0, months: int = 12,
                   unfinished: bool = False, no_docs: bool = False, turnover_payer: bool = False,
                   individual_business: bool = False, year: int | None = None) -> Calc:
    """Земельный налог с юрлиц, земли несельскохозяйственного назначения (НК ст. 427, 429, 431, 432).
    individual_business: физлицо платит по ставкам юрлиц за участок под бизнес или сданный в аренду (НК ст. 437 ч. 10),
    но в сроки для физлиц (ст. 440)."""
    if region not in LEGAL_LAND_RATES_HA:
        raise ValueError("регион: " + ", ".join(LEGAL_LAND_RATES_HA))
    if not 1 <= months <= 12:
        raise ValueError("months от 1 до 12")
    rates, rcite, ywarn = by_year(LEGAL_LAND_RATES, tax_year(year), "NK 429:2", "Ставки земельного налога")
    rate_ha = rates[region]
    mult = 4 if no_docs else (2 if unfinished else 1)
    amount = _round(rate_ha * 1_000_000 * area_m2 / 10_000 * coefficient * mult * months / 12)
    cites = ["NK 435:1" if individual_business else "NK 427:2", rcite]
    warn = ywarn + ["Русский текст таблицы ставок (НК ст. 429 ч. 2 в базе) неофициальный перевод; ставки совпадают с официальным узбекским (сверено тестом): в ответе на русском метка [T2].",
            "[?] Коэффициент района или махалли (0,7–3,0 для Ташкента, НК ст. 429 ч. 5; для областей ещё 0,5–2,0, ч. 4) "
            "задаёт Кенгаш: без него расчёт по базовой ставке."]
    if coefficient != 1.0:
        cites.append("NK 429:5")
    if no_docs:
        cites.append("NK 429:27")
    elif unfinished:
        cites.append("NK 429:25")
        warn.append("Незавершённое строительство: двойная ставка, льготы и понижающие коэффициенты не применяются (НК ст. 429).")
    if months < 12:
        cites.append("NK 427:6")
    if individual_business:
        cites += ["NK 437:10", "NK 440:4"]
        half = amount // 2
        schedule = [("до 15 апреля", half), ("до 15 октября", amount - half)]
        warn.append("[?] НК ст. 437 ч. 10 прямо называет участки под предпринимательство и сдачу в аренду строений и "
                    "помещений; сдача голого участка не названа: ставку юрлиц применяйте как толкование, с пометкой [?].")
        warn.append("Физлицо: льготы НК ст. 436 на участок под бизнес не распространяются (НК ст. 437 ч. 10).")
    elif turnover_payer:
        q = amount // 4
        schedule = [(f"до 20 {m}", q) for m in ("марта", "июня", "сентября", "декабря")]
        schedule[-1] = (schedule[-1][0], amount - 3 * q)
        cites += ["NK 432:2", "NK 431:2"]
    else:
        m = amount // 12
        schedule = [("до 20 января", m)] + [(f"до 10 числа, {MONTHS[i]}", m) for i in range(1, 12)]
        schedule[-1] = (schedule[-1][0], amount - 11 * m)
        cites += ["NK 432:3", "NK 431:2"]
    if not individual_business:
        warn.append("Отчётность по землям несельхозназначения не позднее 20 января (НК ст. 431).")
    warn.append("[?] Льготы НК ст. 428 и понижающие коэффициенты ст. 429 (ЛЭП, связь, железные дороги общего пользования, трубопроводы, аэродромы, карьеры) код не проверяет.")
    return Calc(amount, f"{rate_ha} млн сум/га × {area_m2 / 10_000:g} га × {coefficient} × {mult} × {months}/12",
                cites, warn, schedule)


def payroll(gross: int, *, category: str = "general") -> Calc:
    """Зарплата резидента: «на руки» = начислено − НДФЛ 12%; расходы работодателя = начислено + соцналог.
    Взносы ИНПС не удерживаются сверх НДФЛ: исчисленный НДФЛ уменьшается на их сумму (НК ст. 385 ч. 13 в базе)."""
    from .personal_tax import ndfl
    if gross <= 0:
        raise ValueError("начисленная зарплата должна быть больше 0")
    tax = ndfl(gross)
    soc = social_tax(gross, category=category)
    net = gross - tax.amount
    cites = list(dict.fromkeys(tax.cites + soc.cites + ["NK 385:13"]))
    warn = tax.warnings + soc.warnings[:1] + [
        "Часть НДФЛ идёт на индивидуальный накопительный пенсионный счёт (ИНПС): удержание от этого не растёт (НК ст. 385 ч. 13).",
        "[?] Алименты, удержания по исполнительным листам и прочие удержания код не учитывает."]
    schedule = [("НДФЛ (удерживается из зарплаты)", tax.amount), ("социальный налог (платит работодатель сверху)", soc.amount),
                ("расходы работодателя всего", gross + soc.amount)]
    return Calc(net, f"на руки: {gross} − {tax.amount} (НДФЛ)", cites, warn, schedule)
