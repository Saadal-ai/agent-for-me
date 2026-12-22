"""Госпошлина (ЗРУ-600), штрафные баллы (ПКМ № 296, только uz), гарантии прав ребёнка (ЗРУ-139): 22.12.2026."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.core.acquisition.lexuz_parse import _html_table_rows  # noqa: E402


def test_html_table_rows_rowspan():
    page = ('<div class="TABLE_STD" id="77"><table><tr><td>Статья</td><td>Часть</td><td>Баллы</td></tr>'
            '<tr><td rowspan="2">128^3-модда</td><td>(биринчи қисм)</td><td>0,5</td></tr>'
            '<tr><td>(иккинчи қисм)</td><td>1</td></tr></table></div>')
    assert _html_table_rows(page, "77") == ["Статья | Часть | Баллы",
                                            "128^3-модда | (биринчи қисм) | 0,5",
                                            "128^3-модда | (иккинчи қисм) | 1"]
    assert _html_table_rows(page, "78") == []


def _con():
    from src.core.knowledge import store
    con = store.connect()
    if not (store.get_part(con, "GOSP", "19", language="ru") and store.get_part(con, "ZPRD", "14", language="ru")
            and store.get_part(con, "BALL", "прил2", language="uz")):
        pytest.skip("GOSP, BALL, ZPRD не загружены")
    return con


def test_gap_acts_citations():
    from src.core.verifier.citations import check_answer
    con = _con()
    r = check_answer(con, "[ЗГПР ст. 14 ч. 2] «Поездки за границу могут осуществляться только при согласии обоих родителей»\n"
                          "[ЗГП ст. 19 ч. 1], [ЗГП прил. 1 ч. 1], [ПКМ296 прил. 2 ч. 11 (uz)], [ВМҚ296 5-банд 1-қисм (uz)]")
    assert r.ok, r.errors
    assert [c["code"] for c in r.citations] == ["ZPRD", "GOSP", "GOSP", "BALL", "BALL"]


def test_penalty_points_table():
    from src.core.knowledge import store
    con = _con()
    rows = [p["text"] for p in store.get_part(con, "BALL", "прил2", language="uz")]
    red = [t for t in rows if t.startswith("128^4")]
    assert red and red[0].endswith("| 1")  # проезд на запрещающий сигнал: 1 балл
