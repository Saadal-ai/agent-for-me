"""Поиск по смыслу: без модели и векторов ничего не ломается; с ними близкое по смыслу выше."""
import pytest

from src.core.retrieval import semantic


def test_no_model_gives_empty(monkeypatch, tmp_path):
    monkeypatch.setattr(semantic, "MODEL_DIR", tmp_path)
    assert semantic.semantic_hits("штраф за красный свет") == []


@pytest.mark.skipif(not semantic.available(), reason="нет модели models/e5-small")
def test_meaning_closer():
    q = semantic.embed(["можно ли ехать по автобусной полосе"], "query")[0]
    a, b = semantic.embed(["Движение по полосе для маршрутных транспортных средств запрещено",
                           "Наследство принимается в течение шести месяцев"])
    assert a @ q > b @ q
