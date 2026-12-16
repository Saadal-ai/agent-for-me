"""Эталоны финансового агента по Закону «О бухгалтерском учете»: нормы есть в базе, must_say есть в тексте."""
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
GOLD = ROOT / "agents/finance/gold/law_gold.jsonl"


def test_law_gold_norms_exist():
    from src.core.conductor import route
    from src.core.knowledge import store
    con = store.connect()
    if not store.get_part(con, "BUX", "29", language="ru"):
        pytest.skip("Закон о бухучёте не загружен")
    recs = [json.loads(x) for x in GOLD.read_text("utf-8").splitlines() if x.strip()]
    assert {r["split"] for r in recs} == {"train", "dev", "test"}
    for r in recs:
        lang = "uz" if r["lang"] == "uz" else "ru"
        text = ""
        for c in r["expected_citations"]:
            code, rest = c.split(" ", 1)
            art, part = rest.split(":")
            rows = store.get_part(con, code, art, language=lang) or store.get_part(con, code, art, language="uz")
            assert len(rows) >= int(part), c
            text += rows[int(part) - 1]["text"]
        for m in r["must_say"]:
            assert m.lower() in text.lower(), (r["id"], m)
        rt = route(con, r["question"])
        assert (rt.agent, rt.domain) == ("finance", "accounting"), r["id"]


def test_nsbu21_loaded_as_account_groups():
    from src.core.knowledge import store
    con = store.connect()
    rows = store.get_part(con, "NSBU21", "6000", language="uz")
    if not rows:
        pytest.skip("НСБУ 21 не загружен")
    assert rows[0]["article_title"].startswith("Мол етказиб берувчилар")
    assert any("6010" in r["text"] for r in rows)
    n = con.execute("SELECT count(DISTINCT article) FROM fragments WHERE code='NSBU21'").fetchone()[0]
    assert n >= 80


def test_nsbu5_nsbu4_loaded_as_points():
    from src.core.knowledge import store
    from src.core.verifier.citations import check_answer
    con = store.connect()
    if not store.get_part(con, "NSBU5", "39", language="uz") or not store.get_part(con, "NSBU4", "62", language="uz"):
        pytest.skip("НСБУ 5 или 4 не загружены")
    assert "ФИФО" in store.get_part(con, "NSBU4", "62", 4, language="uz")[0]["text"]
    for code, n_min in (("NSBU5", 50), ("NSBU4", 90)):
        n = con.execute("SELECT count(DISTINCT article) FROM fragments WHERE code=?", (code,)).fetchone()[0]
        assert n >= n_min, code
    r = check_answer(con, "[НСБУ 5 п. 39 ч. 2], [БҲМС 4 62-band 4-qism], [НСБУ 21 сч. 0100 ч. 17]")
    assert r.ok, r.errors
    assert {c["language"] for c in r.citations} == {"uz"}


def test_posob_loaded_and_cited():
    from src.core.knowledge import store
    from src.core.verifier.citations import check_answer
    con = store.connect()
    if not store.get_part(con, "POSOB", "24", language="ru"):
        pytest.skip("Положение о пособиях не загружено")
    assert "60 процентов" in store.get_part(con, "POSOB", "24", 3, language="ru")[0]["text"]
    r = check_answer(con, "[ПКМ314 п. 24 ч. 3] и [ПКМ314-2 п. 6 ч. 4] и [VMQ314 24-band 2-qism (uz)]")
    assert r.ok, r.errors
    assert [c["code"] for c in r.citations] == ["POSOB", "POSOB2", "POSOB"]


def test_civil_codes_loaded_and_cited():
    from src.core.knowledge import store
    from src.core.verifier.citations import check_answer
    con = store.connect()
    if not store.get_part(con, "GRK", "1135", language="ru") or not store.get_part(con, "SK", "99", language="ru"):
        pytest.skip("ГК или СК не загружены")
    assert store.get_part(con, "GRK", "150", 1, language="ru")[0]["text"].startswith("Общий срок исковой давности")
    n = con.execute("SELECT count(DISTINCT article) FROM fragments WHERE code='GRK' AND language='ru'").fetchone()[0]
    assert n >= 1100  # обе части кодекса
    r = check_answer(con, "[ГК ст. 1135 ч. 1], [СК ст. 99 ч. 1], [ГПК ст. 1], [FK 150-modda 1-qism (uz)]")
    assert r.ok, r.errors
    assert [c["code"] for c in r.citations] == ["GRK", "SK", "GPK", "GRK"]


def test_consumer_and_osago_loaded_and_cited():
    from src.core.knowledge import store
    from src.core.verifier.citations import check_answer
    con = store.connect()
    if not store.get_part(con, "ZPP", "13", language="ru") or not store.get_part(con, "OSAGO", "6", language="ru"):
        pytest.skip("законы о потребителях и ОСАГО не загружены")
    r = check_answer(con, "[ЗЗПП ст. 18 ч. 1], [ОСАГО ст. 9 ч. 1], [IHHQ 18-modda 1-qism (uz)], [OSAGO 25-modda 8-qism (uz)]")
    assert r.ok, r.errors
    assert [c["code"] for c in r.citations] == ["ZPP", "OSAGO", "ZPP", "OSAGO"]


def test_consumer_router():
    from src.core.conductor import route
    from src.core.knowledge import store
    con = store.connect()
    if not store.get_part(con, "ZPP", "13", language="ru"):
        pytest.skip("закон о потребителях не загружен")
    assert route(con, "Купил бракованный телефон, магазин не меняет. Что делать?").domain == "civil_family"


def test_trade_rules_loaded_and_cited():
    from src.core.knowledge import store
    from src.core.verifier.citations import check_answer
    con = store.connect()
    if not store.get_part(con, "TORG2", "5", language="ru"):
        pytest.skip("правила торговли (ПКМ № 75) не загружены")
    r = check_answer(con, "[ПРТ п. 99 ч. 1], [ПРТ2 п. 5], [ПРТ 3 п. 2], [ЧСҚ2 8-банд (uz)]")
    assert r.ok, r.errors
    assert [c["code"] for c in r.citations] == ["TORG", "TORG2", "TORG3", "TORG2"]
    # пункт перечня получает заголовок приложения: без него «не подлежит обмену» не находится
    assert "не подлежащих возврату или обмену" in store.get_part(con, "TORG2", "5", language="ru")[0]["article_title"]
