"""ДПС и водители (ПКМ № 975), Закон «О дорожном движении» (ЗРУ-900), штрафстоянки (ПКМ № 149): 17.12.2026."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.core.acquisition.lexuz_parse import _table_sections  # noqa: E402


def test_table_sections_split_by_roman_headings():
    text = "№\n\nНазвание заболеваний\n\n\nI. Наркологические заболевания\n\n\nДля всех\n\n\n1.\n\nВсе наркологические\n\n\nII. Психические заболевания\n\nШизофрения"
    assert _table_sections(text) == ["I. Наркологические заболевания; Для всех; Все наркологические",
                                     "II. Психические заболевания; Шизофрения"]


def _con():
    from src.core.knowledge import store
    con = store.connect()
    if not store.get_part(con, "DPS", "18", language="ru") or not store.get_part(con, "ZDD", "46", language="ru"):
        pytest.skip("ПКМ № 975 и Закон «О дорожном движении» не загружены")
    return con


def test_traffic_citations():
    from src.core.verifier.citations import check_answer
    con = _con()
    r = check_answer(con, "[ПКМ975 п. 18 ч. 4] «не представлять документы сотруднику ДПС, осуществляющему службу без мобильной видеокамеры» (неофиц.)\n"
                          "[ЗДД ст. 46 ч. 5] «Лишение права на управление транспортными средствами применяется судом»\n"
                          "[ЗДД прил. 1 ч. 4] «Эпилепсия»\n"
                          "[ПКМ149 п. 11 ч. 1], [ВМҚ975 18-банд 4-қисм (uz)], [ЙҲТҚ 46-модда 5-қисм (uz)], [ПКМ975 п. 36^3]")
    assert r.ok, r.errors
    assert [c["code"] for c in r.citations] == ["DPS", "ZDD", "ZDD", "STOY", "DPS", "ZDD", "DPS"]


def test_traffic_structure():
    from src.core.knowledge import store
    con = _con()
    # подпись и реквизиты закона не приписываются последней статье, приложение отдельно
    assert len(store.get_part(con, "ZDD", "58", language="ru")) == 1
    assert "противопоказаний" in store.get_part(con, "ZDD", "прил1", 1, language="ru")[0]["article_title"]
    # пометка «Неофициальный перевод» у отдельного абзаца ставит флаг только ему
    flags = [r["unofficial_translation"] for r in store.get_part(con, "DPS", "8", language="ru")]
    assert flags[0] and not all(flags)
    if store.get_part(con, "STOY", "1", language="ru"):
        assert store.get_part(con, "STOY", "1", 1, language="ru")[0]["article_title"].startswith("Положение о порядке")


def test_traffic_router_and_search():
    from src.core.conductor import route
    from src.core.retrieval.search import search
    con = _con()
    assert route(con, "Гаишник остановил меня без боди-камеры, обязан ли я показывать документы?").domain == "admin"
    codes = {(h["code"], h["article"]) for h in search(con, "Гаишник без нагрудной камеры требует документы", k=8)}
    assert ("DPS", "18") in codes
