"""Алименты на несовершеннолетних детей кодом по Семейному кодексу (СК ст. 99).

Доля заработка на всех детей вместе (1/4, 1/3, 1/2), но не меньше 26,5% МРОТ на каждого ребёнка (ст. 99 ч. 2).
МРОТ берётся из knowledge/reference/mrot_history.csv (сверен с указами)."""
from __future__ import annotations

from datetime import date
from fractions import Fraction

from .personal_tax import MROT_CSV, Calc, _ref_value, _round

SHARES = {1: Fraction(1, 4), 2: Fraction(1, 3)}  # 3 и более: 1/2
MIN_PER_CHILD_PCT = 26.5


def child_support(monthly_income: int, children: int, day: date) -> Calc:
    if children < 1:
        raise ValueError("детей должно быть не меньше одного")
    if monthly_income < 0:
        raise ValueError("доход не может быть отрицательным")
    share = SHARES.get(children, Fraction(1, 2))
    by_share = _round(monthly_income * share.numerator / share.denominator)
    ref = _ref_value(MROT_CSV, day)
    min_each = _round(ref.value * MIN_PER_CHILD_PCT / 100)
    min_total = min_each * children
    amount = max(by_share, min_total)
    warn = [f"[?] МРОТ {ref.value} сум на {day:%d.%m.%Y} ({ref.basis}).",
            "[?] Доли действуют, если родители не заключили соглашение (СК ст. 98, 133); суд может уменьшить или увеличить долю с учётом положения сторон (СК ст. 99 ч. 1).",
            "[?] С каких доходов удерживаются алименты, решает перечень (СК ст. 104): код берёт доход, который вы назвали.",
            "[?] Удержания по исполнительному листу и твёрдую денежную сумму (СК ст. 102) код не считает."]
    if amount > by_share:
        warn.insert(0, f"Доля {share} от дохода ({by_share}) меньше минимума {MIN_PER_CHILD_PCT}% МРОТ на каждого ребёнка: "
                       f"взыскивается не меньше {min_total} ({children} × {min_each}).")
    formula = f"max({monthly_income} × {share}, {children} × {MIN_PER_CHILD_PCT}% × {ref.value})"
    schedule = [(f"на каждого ребёнка (поровну), из {children}", _round(amount / children)),
                ("минимум на одного ребёнка", min_each)]
    return Calc(amount, formula, ["SK 99:1", "SK 99:2"], warn, schedule)
