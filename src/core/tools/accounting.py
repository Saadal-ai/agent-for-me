"""Амортизация основных средств кодом по НСБУ № 5 (с 01.01.2025), пп. 39–42.

Числа считает только код. Ссылки идут на пункты НСБУ 5 в базе (код NSBU5, текст на узбекском).
Тест tests/test_accounting.py сверяет, что формулы стоят на тех частях пунктов, на которые ссылаются.
"""
from __future__ import annotations

from .personal_tax import Calc, _round

METHODS = ("straight", "production", "double_declining", "sum_of_years")
NOT_DEPRECIATED_CITE = "НСБУ5 п. 38 ч. 2–9"  # ч. 1 только вводная фраза, перечень в ч. 2–9


def _spread(total: int, weights: list[float]) -> list[int]:
    """Делит сумму по весам с округлением до сума так, чтобы сумма частей точно равнялась total."""
    s = sum(weights)
    out = [_round(total * w / s) for w in weights]
    if out:
        out[-1] += total - sum(out)
    return out


def depreciation(cost: int, life_years: int, *, method: str = "straight", salvage: int = 0, year: int = 1,
                 units_total: float | None = None, units_year: float | None = None) -> Calc:
    """Амортизация за год `year` (1 = первый год службы) и график по годам.

    cost: бошланғич қиймат (НСБУ 5 п. 3 ч. 6); salvage: тугатиш қиймати (п. 3 ч. 7);
    амортизируемая стоимость = cost − salvage (п. 3 ч. 3).
    """
    if method not in METHODS:
        raise ValueError(f"метод: один из {', '.join(METHODS)}")
    if cost <= 0 or life_years <= 0 or not 0 <= salvage < cost:
        raise ValueError("нужны cost > 0, life_years > 0 и 0 ≤ salvage < cost")
    if not 1 <= year <= life_years and method != "production":
        raise ValueError("year должен быть от 1 до срока службы")
    base = cost - salvage
    sp = lambda n: f"{n:,}".replace(",", " ")
    warn = [f"[?] Не амортизируются земля, продуктивный скот, библиотечный фонд, законсервированные и полностью "
            f"самортизированные объекты и др., полный перечень в {NOT_DEPRECIATED_CITE}: код этого не проверяет.",
            "[?] Метод выбирает организация в учётной политике; код не проверяет, какой метод в ней записан."]
    cites = ["NSBU5 3:3", "NSBU5 3:4"]
    schedule: list[tuple[str, int]] = []
    if salvage == 0:
        warn.append("[?] Ликвидационная стоимость принята равной 0 (не задана): уточните её, она уменьшает амортизируемую стоимость (п. 3 ч. 3, ч. 7).")

    if method == "straight":
        per_year = _spread(base, [1] * life_years)
        cites += ["NSBU5 39:2", "NSBU5 39:3", "NSBU5 39:4", "NSBU5 39:5"]
        amount = per_year[year - 1]
        formula = f"({sp(cost)} − {sp(salvage)}) / {life_years} лет; в месяц ≈ {sp(_round(base / life_years / 12))}"
        schedule = [(f"год {i + 1}", x) for i, x in enumerate(per_year)]
    elif method == "sum_of_years":
        weights = [life_years - i for i in range(life_years)]
        per_year = _spread(base, weights)
        n = sum(weights)
        cites += ["NSBU5 40:1", "NSBU5 40:3", "NSBU5 42:1", "NSBU5 42:2"]
        amount = per_year[year - 1]
        formula = f"({sp(cost)} − {sp(salvage)}) × {weights[year - 1]}/{n}"
        schedule = [(f"год {i + 1}", x) for i, x in enumerate(per_year)]
        warn.append("[?] Ускоренный метод разрешён при интенсивном использовании или сильном влиянии "
                    "научно-технического прогресса (НСБУ 5 п. 40): это условие код не проверяет.")
    elif method == "double_declining":
        rate = 2 / life_years
        residual, per_year = cost, []
        for _ in range(life_years):
            x = min(_round(residual * rate), residual - salvage)
            per_year.append(max(x, 0))
            residual -= per_year[-1]
        cites += ["NSBU5 40:1", "NSBU5 40:2", "NSBU5 41:2", "NSBU5 41:3", "NSBU5 41:4"]
        amount = per_year[year - 1]
        start = cost - sum(per_year[:year - 1])
        formula = f"{sp(start)} (остаточная на начало года) × 2 × 1/{life_years}"
        schedule = [(f"год {i + 1}", x) for i, x in enumerate(per_year)]
        warn.append("[?] Ускоренный метод разрешён при интенсивном использовании или сильном влиянии "
                    "научно-технического прогресса (НСБУ 5 п. 40): это условие код не проверяет.")
        if residual > salvage:
            warn.append(f"[?] После {life_years} лет остаточная стоимость {sp(residual)} выше ликвидационной "
                        f"{sp(salvage)}: стандарт (п. 41) не говорит, как списать остаток; решение за бухгалтером.")
    else:
        if not units_total or units_year is None or units_total <= 0 or units_year < 0:
            raise ValueError("для production нужны units_total > 0 и units_year ≥ 0")
        cites += ["NSBU5 39:6", "NSBU5 39:8", "NSBU5 39:9"]
        amount = _round(base * units_year / units_total)
        formula = f"({sp(cost)} − {sp(salvage)}) × {units_year:g} / {units_total:g}"
    return Calc(amount, formula, cites, warn, schedule)
