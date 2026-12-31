"""Расчёты личных налогов кодом (PLATFORM.md, раздел 8: «все числа считает код»). Модель объясняет и ссылается.

Каждая функция возвращает сумму и список норм [НК ст. N ч. M], на которых держится расчёт,
и предупреждения [?] для всего, что задаёт не закон, а ввод пользователя или непроверенный справочник.
Значения ставок взяты из Налогового кодекса в базе (тест сверяет их с текстом нормы).
"""
from __future__ import annotations

import csv
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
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


NEW_LAW = "ЗРУ-1216 от 29.12.2026"  # ставки с 01.01.2027; текст только в скане, knowledge/reference/scan_editions.yaml


def tax_year(year: int | None) -> int:
    """Год, за который считают налог: по умолчанию текущий в Ташкенте. Ставок имущества и земли до 2026 года в коде нет."""
    year = year or datetime.now(timezone(timedelta(hours=5))).year
    if year < 2026:
        raise ValueError(f"ставок за {year} год в расчёте нет, только с 2026 года")
    return year


def by_year(table: dict, year: int, cite: str, what: str) -> tuple:
    """(ставки года, ссылка на норму, предупреждения). table: {2026: …, 2027: …}, ставки действуют с 1 января."""
    if year == 2026:
        return table[2026], cite, [f"{what} за 2027 год другие ({NEW_LAW}): считайте с --year 2027."]
    warn = [f"{what} за {year} год по {NEW_LAW}: на lex.uz пока только скан закона, в самом тексте НК ещё прежние."]
    if year > 2027:
        warn.append(f"[?] Взяты ставки 2027 года: проверьте, не изменил ли их закон на {year} год.")
    return table[2027], cite + " ред. 01.01.2027 (uz)", warn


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


# до 200 кв. м; в городе до 500; в городе свыше 500; не в городе свыше 200; бизнес
PROPERTY_RATES = {2026: (0.36, 0.48, 0.64, 0.48, 1.5), 2027: (0.38, 0.5, 0.68, 0.5, 1.5)}


def property_rate(area_m2: float, *, in_city: bool, business: bool, year: int = 2026) -> tuple[float, str]:
    small, mid, big, rural, biz = PROPERTY_RATES[min(year, 2027)]
    if business:
        return biz, "NK 422:2 (п. 4)"
    if area_m2 <= 200:
        return small, "NK 422:2 (п. 1)"
    if not in_city:
        return rural, "NK 422:2 (п. 3)"
    return (mid, "NK 422:2 (п. 2)") if area_m2 <= 500 else (big, "NK 422:2 (п. 2)")


def property_tax(cadastral_value: int, area_m2: float, *, in_city: bool = True, business: bool = False,
                 months: int = 12, coefficient: float = 1.0, year: int | None = None) -> Calc:
    """Налог на имущество физлиц за год: база × ставка × коэффициент × месяцы/12; оплата двумя частями."""
    if not 0 < months <= 12:
        raise ValueError("месяцев владения от 1 до 12")
    if not 0.7 <= coefficient <= 1.3:
        raise ValueError("коэффициент области от 0,7 до 1,3 (НК ст. 422 ч. 4)")
    year = tax_year(year)
    _, _, warnings = by_year(PROPERTY_RATES, year, "", "Ставки налога на имущество")
    base = cadastral_value
    cites = ["NK 420:1"]
    if not business and cadastral_value < PROPERTY_MIN_BASE:
        base = PROPERTY_MIN_BASE
        cites.append("NK 420:3")
        warnings.append("Кадастровая стоимость ниже минимума: база взята 42 000 000 сумов.")
    rate, rcite = property_rate(area_m2, in_city=in_city, business=business, year=year)
    cites.append(rcite + (" ред. 01.01.2027 (uz)" if year > 2026 else ""))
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
        # Официальный узбекский текст на lex.uz уже с изменением (17.12.2026), русский перевод ещё нет.
        warnings.append(f"Пеня ограничена суммой недоимки {unpaid}: ЗРУ-1205 от 11.12.2026 дополнил НК ст. 110 ч. 12 "
                        "(в официальном узбекском тексте уже есть, русский перевод на lex.uz ещё без изменения).")
        amount = unpaid
    return Calc(amount, f"{unpaid} × {days} дн. × ставка/300 %", ["NK 110:3", "NK 110:11", "NK 110:12"], warnings)


# НК ст. 437 ч. 1 (в базе ч. 2, таблица): базовые ставки земельного налога с физлиц, сумов за 1 кв. м
LAND_RATES = {2026: {
    "tashkent_1": 1856, "tashkent_2": 1574, "tashkent_3": 1290, "tashkent_4": 1014, "tashkent_5": 725,
    "karakalpakstan": 377, "andijan": 463, "bukhara": 377, "jizzakh": 377, "kashkadarya": 377, "navoi": 377,
    "namangan": 463, "samarkand": 463, "surkhandarya": 353, "syrdarya": 297, "tashkent_region": 392,
    "fergana": 392, "khorezm": 377,
}, 2027: {
    "tashkent_1": 1967, "tashkent_2": 1668, "tashkent_3": 1367, "tashkent_4": 1075, "tashkent_5": 768,
    "karakalpakstan": 400, "andijan": 491, "bukhara": 400, "jizzakh": 400, "kashkadarya": 400, "navoi": 400,
    "namangan": 491, "samarkand": 491, "surkhandarya": 374, "syrdarya": 315, "tashkent_region": 415,
    "fergana": 415, "khorezm": 400,
}}
LAND_BASE_RATES = LAND_RATES[2026]


def land_tax(area_m2: float, region: str, *, coefficient: float = 1.0, months: int = 12,
             triple: bool = False, year: int | None = None) -> Calc:
    """Земельный налог с физлица (земли несельхозназначения): площадь × базовая ставка × местный коэффициент."""
    if region not in LAND_BASE_RATES:
        raise ValueError("регион: " + ", ".join(LAND_BASE_RATES))
    if not 0 < months <= 12:
        raise ValueError("месяцев от 1 до 12")
    rates, cite, warns = by_year(LAND_RATES, tax_year(year), "NK 437:2", "Ставки земельного налога")
    rate = rates[region]
    cites = ["NK 435:1", cite]
    if coefficient != 1.0:
        cites += ["NK 437:4", "NK 437:5"]
    else:
        warns.append("[?] Конкретная ставка = базовая × коэффициенты Кенгашей (области 0,5–2,0; район или махалля "
                     "0,7–3,0, НК ст. 437 ч. 4–5 в базе): взят 1,0, уточните в платёжном извещении или в налоговой.")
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


# --- Освобождения от НДФЛ (НК ст. 378) и частичное освобождение (НК ст. 380) ---
# Пределы заданы в кратных МРОТ или БРВ; значения МРОТ и БРВ берутся из knowledge/reference (сверены с указами).
MROT_CSV = Path("knowledge/reference/mrot_history.csv")
BRV_CSV = Path("knowledge/reference/brv_history.csv")

# вид: (кратность, единица, норма в базе, описание). Номера частей базы, не кодекса.
EXEMPT_LIMITS = {
    "material_aid": (4.22, "mrot", "NK 378:4", "материальная помощь (кроме случая смерти) за налоговый период"),
    "material_aid_death": (4.22, "mrot", "NK 378:3", "материальная помощь в связи со смертью работника или члена его семьи"),
    "gifts": (2.11, "mrot", "NK 378:18", "подарки от работодателя за налоговый период"),
    "mortgage": (80, "mrot", "NK 378:31", "доходы на погашение ипотеки и процентов за налоговый период"),
    "courses": (8, "brv", "NK 378:40", "доходы на взносы международным организациям и платные курсы за налоговый период"),
    "invest": (100, "mrot", "NK 378:45", "доходы на индивидуальный инвестиционный счёт за налоговый период"),
}
# НК ст. 380 ч. 1: в месяц не облагается 1,41 МРОТ, для лиц из п. 3 (инвалидность с детства, I и II группы) 3 МРОТ
BENEFIT_380 = {"general": (1.41, ["NK 380:1"]), "disabled": (3.0, ["NK 380:1", "NK 380:4"])}


def _ref_value(path: Path, day: date):
    from . import brv as _b
    return _b.brv_on(day, _b.load(path))


def ndfl_exempt(kind: str, amount: int, day: date) -> Calc:
    """НДФЛ с дохода, который освобождён в пределах лимита НК ст. 378: облагается только превышение."""
    if kind not in EXEMPT_LIMITS:
        raise ValueError("вид освобождения: " + ", ".join(EXEMPT_LIMITS))
    mult, unit, cite, what = EXEMPT_LIMITS[kind]
    ref = _ref_value(MROT_CSV if unit == "mrot" else BRV_CSV, day)
    limit = _round(mult * ref.value)
    taxable = max(0, amount - limit)
    rate, rcite = NDFL_RESIDENT["general"]
    name = "МРОТ" if unit == "mrot" else "БРВ"
    warns = [f"[?] {name} {ref.value} сум на {day:%d.%m.%Y} ({ref.basis}); лимит взят по значению на эту дату; как считать лимит, если {name} менялся в течение года, код не проверял."]
    if kind == "gifts":
        warns.append("Льгота только для подарков в натуральной форме (вещью) работникам (НК ст. 378, ч. 19 в базе); "
                     "подарок деньгами облагается полностью: тогда считайте calc ndfl.")
    if kind == "mortgage":
        warns.append("[?] Льгота по ипотеке действует при условиях НК ст. 378 (жильё впервые, кредит банка): проверьте их по тексту нормы.")
    if kind == "invest":
        warns.append("[?] Деньги нельзя забирать со счёта 12 месяцев, иначе налог удерживается (НК ст. 378, п. 23).")
    cites = [cite, rcite] + (["NK 378:19"] if kind == "gifts" else [])
    return Calc(_round(taxable * rate / 100),
                f"{what}: лимит {mult} × {ref.value} = {limit}; облагается {amount} − {limit} = {taxable}; × {rate}%",
                cites, warns)


def ndfl_benefit(monthly_income: int, months: int, day: date, *, group: str = "general") -> Calc:
    """НДФЛ с учётом частичного освобождения НК ст. 380 (льготные категории): с каждого месяца
    не облагается 1,41 МРОТ (для лиц с инвалидностью с детства, I и II групп 3 МРОТ)."""
    if group not in BENEFIT_380:
        raise ValueError("group: general или disabled")
    if not 1 <= months <= 12:
        raise ValueError("months от 1 до 12")
    mult, cites = BENEFIT_380[group]
    ref = _ref_value(MROT_CSV, day)
    exempt = _round(mult * ref.value)
    per_month = max(0, monthly_income - exempt)
    rate, rcite = NDFL_RESIDENT["general"]
    monthly_tax = _round(per_month * rate / 100)
    warns = [f"[?] МРОТ {ref.value} сум на {day:%d.%m.%Y} ({ref.basis}); за месяцы до смены МРОТ считайте отдельно.",
             "[?] Льгота только по документам (НК ст. 380 ч. 9) и только одна, если оснований несколько (ч. 11); "
             "проверьте, что владелец входит в перечень ч. 1 (п. 1–7)."]
    if group == "disabled":
        warns.append("[?] Русский текст НК ст. 380 ч. 4 в базе неофициальный перевод: сверяйте с узбекским.")
    return Calc(monthly_tax * months,
                f"{monthly_income} − {mult} × {ref.value} ({exempt}) = {per_month}; × {rate}% = {monthly_tax} в месяц; × {months} мес.",
                cites + ["NK 380:12", rcite], warns)
