"""ЗРУ-1216 от 29.12.2026 (скан на lex.uz): изменённые части НК и закона о госпошлине, ставки 2027 года."""
import pytest

from src import cli
from src.core.knowledge import store
from src.core.pending import pending_for
from src.core.tools import business_tax as bt
from src.core.tools import personal_tax as pt
from src.core.verifier.citations import check_answer


@pytest.fixture(scope="module")
def con():
    c = store.connect()
    if not store.get_part(c, "NK", "461", language="uz"):
        pytest.skip("НК не загружен")
    return c


def one(con, code, art, part, day):
    r = store.get_future(con, code, art, language="uz", part=part, effective_from=day)
    assert len(r) == 1, (code, art, part, day)
    return r[0]["text"]


def test_parts_point_to_base(con):
    """Изменённая или исключённая часть есть в базе, новая не занимает чужой номер. Упало после обновления НК:
    lex.uz внёс изменения, значит удалить запись из scan_editions.yaml и поправить ссылки «ред.»."""
    for code in ("NK", "GOSP"):
        for r in store.scan_editions(code):
            have = bool(store.get_part(con, code, r["article"], r["part"], language="uz"))
            if r["article"] == "465" and r["part"] > 4:
                continue  # части 5–11 изложены заново
            assert have == (r["kind"] != "new"), (code, r["article"], r["part"])
            if r["kind"] == "changed":
                assert store.get_part(con, code, r["article"], r["part"], language="uz")[0]["text"] != r["text"]


def test_threshold(con):
    for a, p in (("237", 3), ("294", 6), ("461", 2), ("461", 3), ("462", 6), ("462", 7), ("462", 8), ("462", 22), ("465", 4)):
        t = one(con, "NK", a, p, "01.06.2026")
        assert "ўн икки минг баравари" in t and "миллиард" not in t
    assert bt.turnover_threshold(2025) == 1_000_000_000
    assert bt.turnover_threshold(2026) == 4_944_000_000 and bt.turnover_threshold(2027) == 5_280_000_000
    old = bt.turnover_tax(10, year_income=1_200_000_000, year=2026)
    assert any("до 01.06.2026" in w for w in old.warnings) and not any("вместо налога" in w for w in old.warnings)


def test_rates_2027_match_scan(con):
    uz = lambda v: f"{v:g}".replace(".", ",")
    t = one(con, "NK", "422", 2, "01.01.2027")
    assert [x for x in ("0,38", "0,5", "0,68", "1,5") if f"| {x}" in t] == [uz(v) for v in sorted(set(pt.PROPERTY_RATES[2027]))]
    names = {"karakalpakstan": "Қорақалпоғистон Республикаси", "andijan": "Андижон вилояти", "bukhara": "Бухоро вилояти",
             "jizzakh": "Жиззах вилояти", "kashkadarya": "Қашқадарё вилояти", "navoi": "Навоий вилояти", "namangan": "Наманган вилояти",
             "samarkand": "Самарқанд вилояти", "surkhandarya": "Сурхондарё вилояти", "syrdarya": "Сирдарё вилояти",
             "tashkent_region": "Тошкент вилояти", "fergana": "Фарғона вилояти", "khorezm": "Хоразм вилояти"}
    names |= {f"tashkent_{i}": f"{i} зона" for i in range(1, 6)}
    land, ha = one(con, "NK", "437", 2, "01.01.2027"), one(con, "NK", "429", 2, "01.01.2027")
    for k, n in names.items():
        v = pt.LAND_RATES[2027][k]
        assert f"{n} | {v:,}".replace(",", " ") in land, k
        assert f"{n} | {uz(bt.LEGAL_LAND_RATES[2027][k])}" in ha, k
        assert 1 < v / pt.LAND_RATES[2026][k] < 1.1 and 1 < bt.LEGAL_LAND_RATES[2027][k] / bt.LEGAL_LAND_RATES[2026][k] < 1.1, k
    assert "уч миллион етти юз қирқ минг" in one(con, "NK", "412", 5, "01.01.2027")
    assert "0,74" in one(con, "NK", "415", 3, "01.01.2027")


def test_calc_by_year():
    assert pt.property_tax(100_000_000, 70, year=2026).amount == 360_000
    c = pt.property_tax(100_000_000, 70, year=2027)
    assert c.amount == 380_000 and any("ред. 01.01.2027" in x for x in c.cites)
    assert pt.land_tax(600, "samarkand", year=2027).amount == 294_600
    assert bt.legal_land_tax(10_000, "samarkand", year=2027).amount == 54_900_000
    assert bt.legal_property_tax(1, 100, year=2027).amount == round(3_740_000 * 100 * 0.015)
    with pytest.raises(ValueError):
        pt.property_tax(1, 1, year=2025)
    with pytest.raises(ValueError):
        bt.profit_tax(1, category="markets", year=2027)


def test_citation_and_cli(con, capsys):
    ok = check_answer(con, "Предел 12 000 БРВ [НК ст. 461 ч. 3 ред. 01.06.2026 (uz)] [T1], соцналог [НК ст. 408 ч. 31 ред. 01.04.2027 (uz)] [T1].")
    assert all(c["found"] for c in ok.citations) and len(ok.citations) == 2
    assert not check_answer(con, "[НК ст. 461 ч. 9 ред. 01.06.2026 (uz)]").citations[0]["found"]
    cli.main(["article", "NK", "461"])
    assert "--lang uz" in capsys.readouterr().out
    cli.main(["article", "NK", "461", "--lang", "uz"])
    assert "УЖЕ ДЕЙСТВУЕТ" in capsys.readouterr().out


def test_pending_lists_minor_changes():
    assert any("ЗРУ-1216" in c["law"] for c in pending_for("NK", "289^3", language="ru"))
    assert pending_for("GOSP", "9", language="uz")


def test_new_article_without_text_and_fee_label(con, capsys):
    """Новая статья без текста показывает изложение, а ссылка на закон о госпошлине подписана ЗГП, не НК."""
    cli.main(["article", "NK", "138^1", "--lang", "uz"])
    assert "Новая статья, текста в базе нет" in capsys.readouterr().out
    cli.main(["article", "GOSP", "18", "--lang", "uz"])
    assert "[ЗГП ст. 18 ч. 21 ред. 01.01.2027 (uz)]" in capsys.readouterr().out
    assert any("2030" in c["summary"] for c in pending_for("NK", "274^3"))
