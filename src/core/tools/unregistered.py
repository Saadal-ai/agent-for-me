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

RATES_FROM = date(2026, 1, 1)  # таблица НК ст. 467 действует с этого дня, прежних ставок в базе нет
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


def _sp(n: int) -> str:
    return f"{n:,}".replace(",", " ")


def _months(start: date, end: date) -> list[date]:
    out, y, m = [], start.year, start.month
    while (y, m) <= (end.year, end.month):
        out.append(date(y, m, 1))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def unregistered(income: int, start: date, today: date, *, costs: int = 0) -> Unregistered:
    """income: все поступления от дела с start по today; доход делится по месяцам поровну."""
    if income <= 0 or not 0 <= costs <= income:
        raise ValueError("доход должен быть больше нуля, расходы не больше дохода")
    if start > today:
        raise ValueError("начало работы позже даты расчёта")
    if start < RATES_FROM:
        raise ValueError("ставки налога с оборота до 01.01.2026 в базе нет: посчитайте период с 01.01.2026, "
                         "а о прежних годах скажите, что налог могут доначислить за три года (НК ст. 88 ч. 2)")
    months = _months(start, today)
    rate, item = TURNOVER_RATES["ip_selfemployed"]
    tax = round(income * rate / 100)
    late, notes = 0, []
    for m in months:
        nxt = date(m.year + (m.month == 12), m.month % 12 + 1, 15)  # НК ст. 470 ч. 4 и 7
        if today > nxt:
            p = penya(round(tax / len(months)), nxt, today)
            late += p.amount
            notes += [w for w in p.warnings if "не сверена" in w and w not in notes]
    social = sum(brv_on(m).value for m in months)
    tax_fine = max(round(income * TAX_FINE_PERCENT / 100), TAX_FINE_MIN)
    b = brv_on(today).value
    size = income / b
    low, high, part = next((lo, hi, p) for limit, lo, hi, p in ADMIN_FINES if size >= limit)
    criminal = size >= ESPECIALLY_LARGE
    lines = [
        f"Доход {_sp(income)} сум за {len(months)} мес., это {size:.0f} БРВ (БРВ {_sp(b)} сум на {today:%d.%m.%Y}).",
        "ЗАПЛАТИТЬ ЗА ПРОШЛОЕ:",
        f"  налог с оборота {rate}%: {_sp(tax)} сум [НК ст. 467 ч. 2] ({item} таблицы), пеня примерно {_sp(late)} сум [НК ст. 110 ч. 12]",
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
    if income > TURNOVER_THRESHOLD:
        lines.append("ВНИМАНИЕ: доход больше 1 млрд сумов за год, со дня превышения нужны НДС и налог на прибыль [НК ст. 462 ч. 7]: "
                     "сумма налога выше занижена")
    lines.append("[?] Доход разделён по месяцам поровну, поэтому пеня примерная; выходные в сроках уплаты не учтены.")
    lines.append("[?] Пороги значительного и крупного размера в КоАП ст. 176 не названы, взяты из терминов УК.")
    return Unregistered(tax, late, social, tax_fine, (low * b, high * b), criminal, lines + notes)
