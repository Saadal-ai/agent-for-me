"""Условия и суммы полного ответа, пропавшие из короткой версии для Telegram."""
from src.core.verifier.lost_conditions import LIMIT, lost_conditions, lost_sums

FULL = """# Запрет выезда

- Запрет выезда снимают после полной уплаты долга по алиментам. [ЗИСА ст. 42^1 ч. 5] [T1]
- Другие способы: уплатить алименты вперёд или заключить договор залога. [ЗИСА ст. 42^1 ч. 6] [T1]
- За позднюю регистрацию жилья штраф 5 БРВ. [КоАП ст. 68^1 ч. 4] [T1] Это 2 200 000 сумов (БРВ 440 000 сумов с 01.09.2026).
За землю и здания по той же статье 10 БРВ. [КоАП ст. 68^1 ч. 2] [T1] Это 4 400 000 сумов.

---
Подвал: кроме этого ничего.
"""
SHORT = "**Да, запрет выезда снимут после полной уплаты долга.**\n1. Штраф за регистрацию 2 200 000 сумов.\n"


def test_second_way_is_reported():
    assert any("залога" in x for x in lost_conditions(SHORT, FULL))


def test_nothing_when_condition_kept():
    short = SHORT + "2. Другие способы: уплатите алименты вперёд или заключите договор залога.\n"
    assert not lost_conditions(short, FULL)


def test_other_sum_of_same_article_without_brv_itself():
    assert lost_sums(SHORT, FULL) == ["КоАП ст. 68^1: в короткой нет 4 400 000"]
    assert lost_sums(SHORT + "2. За землю 4 400 000 сумов.\n", FULL) == []


def test_unrelated_article_sums_are_silent():
    assert lost_sums("Запрет выезда снимут.", FULL) == []


def test_uzbek_sums_and_limit():
    full = "Уй-жой учун 2 200 000 сўм [МЖтК 68^1-модда 4-қисм (uz)] [T1]. Ер учун 4 400 000 сўм [МЖтК 68^1-модда 2-қисм (uz)] [T1]."
    assert lost_sums("Жарима 2 200 000 сўм.", full) == ["МЖтК 68^1-модда: в короткой нет 4 400 000"]
    many = "\n".join(f"Запрет выезда снимут, кроме случая номер{chr(1072 + i) * 5} особого рода." for i in range(9))
    assert len(lost_conditions(SHORT, many)) <= LIMIT


def test_empty_texts():
    assert lost_conditions("", "") == [] and lost_sums("", "") == []
