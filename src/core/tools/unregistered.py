"""Работа без регистрации: сколько стоит прошлое время (слепая проверка 25.12.2026, вопрос о тортах).

Одной командой: налог с оборота с пеней, социальный налог, налоговый штраф (НК ст. 219), административный
(КоАП ст. 176) и порог уголовной статьи (УК ст. 188). Код считает суммы, что применят, решают органы:
штрафы здесь варианты, а не слагаемые. Значения сверяет с текстом закона tests/test_unregistered.py.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from .brv import brv_on
from .business_tax import TURNOVER_RATES, TURNOVER_THRESHOLD
from .personal_tax import penya

RATES_FROM = date(2026, 1, 1)  # ставка 1% для ИП и самозанятых действует с этого дня
PAST_FROM = date(2023, 1, 1)   # прежние редакции НК в базе: 2023, 2024, 2025 годы (src.cli past NK 467)
# НК ст. 467 ч. 2 в прежних редакциях: в 2023–2025 годах отдельной ставки для ИП не было
PAST_RATES = {"general": (4, "п. 1"), "retail_city": (4, "п. 2.1"), "retail_other": (2, "п. 2.1"), "retail_remote": (1, "п. 2.1")}
PAST_FLOOR = 100_000_000       # НК ст. 461 ч. 3 прежних редакций: ИП платил налог с оборота с дохода больше 100 млн за год
PAST_NDFL = 12                 # НК ст. 381 ч. 1: до 100 млн ИП платил подоходный по декларации или твёрдую сумму
TAX_FINE_PERCENT, TAX_FINE_MIN = 10, 1_000_000  # НК ст. 219 ч. 10
SIGNIFICANT, LARGE, ESPECIALLY_LARGE = 100, 300, 500  # БРВ: УК терм. ч. 19, 25, 36
ADMIN_FINES = [(LARGE, 10, 50, 6), (SIGNIFICANT, 7, 10, 4), (0, 5, 7, 2)]  # доход от, штраф от и до (БРВ), часть КоАП ст. 176
CRIMINAL_FINE = (300, 600)  # БРВ, УК ст. 188 ч. 2


@dataclass
class Unregistered:
    tax: int
    tax_penya: int
    social: int
    tax_fine: int
    admin_fine: tuple[int, int]
    criminal: bool
    lines: list[str] = field(default_factory=list)
    past: dict[int, tuple[int, int, int]] = field(default_factory=dict)  # год: (доход, налог, пеня)


def _sp(n: int) -> str:
    return f"{n:,}".replace(",", " ")


def _months(start: date, end: date) -> list[date]:
    out, y, m = [], start.year, start.month
    while (y, m) <= (end.year, end.month):
        out.append(date(y, m, 1))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def _late(tax: float, months: list[date], today: date, notes: list[str]) -> int:
    """Пеня помесячно: срок уплаты 15-е число следующего месяца (НК ст. 470; в 2023–2025 годах так же)."""
    late = 0
    for m in months:
        nxt = date(m.year + (m.month == 12), m.month % 12 + 1, 15)
        if today <= nxt:
            continue
        begin = nxt
        if nxt < REFI_KNOWN_FROM:  # ставки ЦБ до 24.03.2025 в базе нет: считаем эти дни по первой известной
            begin = min(today, date.fromordinal(REFI_KNOWN_FROM.toordinal() - 1))
            late += round(tax / len(months) * (begin - nxt).days * REFI_FIRST / 300 / 100)
            if REFI_NOTE not in notes:
                notes.append(REFI_NOTE)
        p = penya(round(tax / len(months)), begin, today)
        late += p.amount
        notes += [w for w in p.warnings if "не сверена" in w and w not in notes]
    return min(late, round(tax))  # пеня не больше самого налога (НК ст. 110 ч. 12, узбекский текст)


REFI_KNOWN_FROM, REFI_FIRST = date(2025, 3, 24), 14  # knowledge/reference/cbu_refinancing.csv
REFI_NOTE = "[?] Ставок ЦБ до 24.03.2025 в базе нет: пеня за эти дни посчитана по 14%, поэтому примерная."


def unregistered(income: int, start: date, today: date, *, costs: int = 0, kind: str = "general") -> Unregistered:
    """income: все поступления от дела с start по today; доход делится по месяцам поровну.
    kind: ставка 2023–2025 годов (услуги и производство general, розница по месту торговли)."""
    if income <= 0 or not 0 <= costs <= income:
        raise ValueError("доход должен быть больше нуля, расходы не больше дохода")
    if start > today:
        raise ValueError("начало работы позже даты расчёта")
    if start < PAST_FROM:
        raise ValueError("ставок до 01.01.2023 в базе нет: посчитайте период с 01.01.2023; "
                         "налог доначисляют за три года после конца налогового периода (НК ст. 88 ч. 2)")
    if kind not in PAST_RATES:
        raise ValueError(f"вид деятельности: {', '.join(PAST_RATES)}")
    months = _months(start, today)
    now = [m for m in months if m >= RATES_FROM]
    share = income / len(months)
    rate, item = TURNOVER_RATES["ip_selfemployed"]
    notes: list[str] = []
    tax_now = round(share * len(now) * rate / 100)
    late_now = _late(tax_now, now, today, notes)
    past, past_lines = {}, []
    for y in sorted({m.year for m in months if m < RATES_FROM}):
        ms = [m for m in months if m.year == y]
        inc, ed = round(share * len(ms)), f"ред. 01.01.{y}"
        if inc > PAST_FLOOR:
            r, it = PAST_RATES[kind]
            t, pen = round(inc * r / 100), 0
            pen = _late(t, ms, today, notes)
            past_lines.append(f"  {y} год, доход {_sp(inc)} сум: налог с оборота {r}%, {_sp(t)} сум [НК ст. 467 ч. 2 {ed}] ({it} таблицы), "
                              f"пеня примерно {_sp(pen)} сум; ставки 1% для ИП тогда не было")
            if inc > TURNOVER_THRESHOLD:
                past_lines.append(f"  ВНИМАНИЕ: за {y} год доход больше 1 млрд сумов, налог с оборота не подходит [НК ст. 461 ч. 3 {ed}]")
        else:
            t, pen = round(inc * PAST_NDFL / 100), 0
            past_lines.append(f"  {y} год, доход {_sp(inc)} сум, не больше 100 млн: налога с оборота не было [НК ст. 461 ч. 3 {ed}], ИП платил "
                              f"подоходный 12% [НК ст. 381 ч. 1 {ed}], до {_sp(t)} сум (по декларации расходы уменьшают сумму), или твёрдую "
                              f"сумму в месяц [НК ст. 383 ч. 2 {ed}]; пеня не посчитана")
        past[y] = (inc, t, pen)
        if date(y + 3, 12, 31) < today:
            past_lines.append(f"  [?] За {y} год три года истекли: доначислить уже не должны, если срок не прерывался [НК ст. 88 ч. 2] [НК ст. 88 ч. 4]")
    tax = tax_now + sum(t for _, t, _ in past.values())
    late = late_now + sum(p for _, _, p in past.values())
    social = sum(brv_on(m).value for m in now)
    tax_fine = max(round(income * TAX_FINE_PERCENT / 100), TAX_FINE_MIN)
    b = brv_on(today).value
    size = income / b
    low, high, part = next((lo, hi, p) for limit, lo, hi, p in ADMIN_FINES if size >= limit)
    criminal = size >= ESPECIALLY_LARGE
    lines = [
        f"Доход {_sp(income)} сум за {len(months)} мес., это {size:.0f} БРВ (БРВ {_sp(b)} сум на {today:%d.%m.%Y}).",
        "ЗАПЛАТИТЬ ЗА ПРОШЛОЕ:",
        *past_lines,
        f"  {'2026 год и позже: ' if past else ''}налог с оборота {rate}%: {_sp(tax_now)} сум [НК ст. 467 ч. 2] ({item} таблицы), пеня примерно {_sp(late_now)} сум [НК ст. 110 ч. 12]",
        *([f"  ВСЕГО налог {_sp(tax)} сум и пеня примерно {_sp(late)} сум"] if past else []),
        f"  социальный налог ИП, 1 БРВ в месяц: до {_sp(social)} сум [НК ст. 408 ч. 2]. [?] Возьмут ли его за время без регистрации, "
        "прямо не сказано: незарегистрированного считают ИП для целей налогообложения [НК ст. 31 ч. 2]; у самозанятых он добровольный [НК ст. 408 ч. 6]",
        "ШТРАФ (варианты, не складывай их: налоговый назначают, если нет признаков административного нарушения или преступления [НК ст. 212 ч. 3]):",
        f"  налоговый, 10% дохода: {_sp(tax_fine)} сум [НК ст. 219 ч. 10]; вдвое меньше ({_sp(tax_fine // 2)} сум), если признать "
        "нарушение и заплатить за 10 дней со дня получения решения [НК ст. 218 ч. 4]",
    ]
    if criminal:
        lines += [
            f"  УГОЛОВНЫЙ РИСК: доход не меньше 500 БРВ ({_sp(ESPECIALLY_LARGE * b)} сум) [УК ст. 188 ч. 1] [УК терм. ч. 36]; штраф от "
            f"{_sp(CRIMINAL_FINE[0] * b)} до {_sp(CRIMINAL_FINE[1] * b)} сум или другое наказание, самое строгое до 5 лет лишения свободы [УК ст. 188 ч. 2]",
            "  впервые освобождают, если за 30 дней со дня обнаружения заплатить налоги и оформиться [УК ст. 188 ч. 3]",
            f"  если дела не будет, административный: от {_sp(low * b)} до {_sp(high * b)} сум с конфискацией [КоАП ст. 176 ч. {part}]",
        ]
    else:
        lines.append(f"  административный: от {_sp(low * b)} до {_sp(high * b)} сум с конфискацией [КоАП ст. 176 ч. {part}]; до уголовного "
                     f"порога 500 БРВ ({_sp(ESPECIALLY_LARGE * b)} сум) [УК терм. ч. 36] осталось {_sp(ESPECIALLY_LARGE * b - income)} сум")
    lines.append("  впервые от административного освобождают за 30 дней [КоАП ст. 176 ч. 7]; на налоговый штраф это не распространяется")
    if costs:
        net = income - costs
        lines.append(f"[?] За вычетом расходов {_sp(costs)} сум остаётся {_sp(net)} сум ({net / b:.0f} БРВ). Считать доход до или после "
                     "расходов, УК и КоАП прямо не говорят; налог с оборота берут со всей выручки [НК ст. 465 ч. 1]")
    if past:
        lines.append("[?] Социальный налог посчитан только с 01.01.2026: БРВ прежних лет в базе нет, а платить его ИП был обязан и тогда "
                     f"[НК ст. 408 ч. 2 ред. 01.01.{max(past)}].")
        lines.append("[?] Доход считают за каждый год отдельно: разложи поступления по годам, от этого зависит, прошёл ли доход 100 млн.")
        lines.append("[?] Пороги штрафов взяты со всего дохода; за какой период его считают, КоАП и УК прямо не говорят.")
    if share * len(now) > TURNOVER_THRESHOLD:
        lines.append("ВНИМАНИЕ: доход больше 1 млрд сумов за год, со дня превышения нужны НДС и налог на прибыль [НК ст. 462 ч. 7]: "
                     "сумма налога выше занижена")
    lines.append("[?] Доход разделён по месяцам поровну, поэтому пеня примерная; выходные в сроках уплаты не учтены.")
    lines.append("[?] Пороги значительного и крупного размера в КоАП ст. 176 не названы, взяты из терминов УК.")
    return Unregistered(tax, late, social, tax_fine, (low * b, high * b), criminal, lines + notes, past)
