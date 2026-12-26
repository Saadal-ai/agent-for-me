"""Условия и суммы полного ответа, пропавшие из короткой версии для Telegram."""
from src.core.verifier.lost_conditions import (LIMIT, key_conditions, lost_conditions, lost_sums,
                                                missing_key_conditions)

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


KEYS = """**Коротко.** Разница ваша.

## Главные условия
- Ставка ломбарда выше предела 0,3% в день. [ЦБ3205 п. 11 ч. 1 (uz)] [T1]
- С наибольшей пеней разница падает до 500 000 сум. [ГК ст. 281 ч. 8] [T1]
- После продажи долг ломбарду погашен полностью. [ГК ст. 289 ч. 7] [T1]

## Расчёт
- Это уже не условие.
"""


def test_key_conditions_section():
    assert len(key_conditions(KEYS)) == 3
    assert key_conditions("## Расчёт\n- пункт") is None
    assert len(key_conditions("## Асосий шартлар\n1. Биринчи шарт.\n2. Иккинчи шарт.")) == 2


def test_missing_key_conditions():
    short = "**Разница ваша.** Ставка ломбарда выше предела: можно 0,3% в день.\n1. С пеней разница может упасть.\n"
    lost = missing_key_conditions(short, KEYS)
    assert len(lost) == 2 and "нет числа 500000" in lost[0] and "погашен" in lost[1]
    whole = short + "2. При наибольшей пене разница падает до 500 000 сум.\n3. После продажи долг ломбарду погашен.\n"
    assert missing_key_conditions(whole, KEYS) == []


def test_draft_section_is_not_searched():
    from src.core.verifier.lost_conditions import _without_drafts
    full = ("## Закон\nА.\n## Проект 1. Расписка\nпункт\n### Подписи\nместо\n## Проекты\nсписок\n"
            "## Чего не делать\nБ.\n## Loyiha\nband\n")
    out = _without_drafts(full)
    assert not [x for x in ("пункт", "место", "список", "band") if x in out]
    assert all(x in out for x in ("А.", "Чего не делать", "Б."))
