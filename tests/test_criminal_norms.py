"""Уголовная статья рядом со штрафом КоАП: таблица, вывод поиска, предупреждение в проверке ответа."""
import pytest

from src import cli
from src.core.knowledge import criminal_norms, store
from src.core.verifier.citations import check_answer


@pytest.fixture(scope="module")
def con():
    c = store.connect()
    if not store.get_part(c, "UK", "184", 1) or not store.get_part(c, "KoAP", "165", 8):
        pytest.skip("КоАП или УК не загружен")
    return c


def test_table_matches_law_texts(con):
    """Каждая пара есть в базе на двух языках, а условие о повторе и размере написано в самой части УК."""
    for n in criminal_norms.load():
        for lang, again, size in (("ru", "административного взыскания", "размере"), ("uz", "маъмурий жазо", "миқдор")):
            rows = store.get_part(con, "UK", n.uk, n.part, language=lang)
            assert rows, (n.uk, n.part, lang)
            text = rows[0]["text"]
            assert (again in text) == n.when.startswith("repeat"), (n.koap, n.uk, n.part, lang)
            if "size" in n.when:
                assert size in text, (n.uk, n.part, lang)
            for p in n.parts or {1}:
                assert store.get_part(con, "KoAP", n.koap, p, language=lang), (n.koap, p, lang)
                assert store.get_part(con, "KoAP", n.koap, p + 1, language=lang), (n.koap, p + 1, lang)
        assert n.when == "repeat" or n.note, n


def _warned(con, text, uk):
    return any(f"УК ст. {uk} " in w and "уголовная" in w for w in check_answer(con, text).warnings)


@pytest.mark.parametrize("fine,uk", [
    ("[КоАП ст. 131 ч. 2]", "261^1"), ("[КоАП ст. 185^4 ч. 2]", "244^4"), ("[КоАП ст. 165 ч. 8]", "190"),
    ("[КоАП ст. 41 ч. 2]", "140"), ("[КоАП ст. 135 ч. 6]", "261^2"),
])
def test_check_warns_until_criminal_article_is_named(con, fine, uk):
    assert _warned(con, f"Штраф {fine}.", uk)
    assert not _warned(con, f"Штраф {fine}. Повторно это уже преступление [УК ст. {uk} ч. 1].", uk)


@pytest.mark.parametrize("text", [
    "Без прав при себе штраф 1 БРВ [КоАП ст. 135 ч. 2].",          # пара только для лишённых прав
    "Без лицензии это нарушение [КоАП ст. 165 ч. 7].",             # названо нарушение, а не штраф
    "Штраф работодателю за задержку зарплаты [КоАП ст. 49 ч. 2].",  # увольнения и травмы в ответе нет
])
def test_check_is_silent(con, text):
    assert not [w for w in check_answer(con, text).warnings if "уголовная" in w]


def test_dangerous_services_only_for_health_topics(con):
    assert _warned(con, "Уколы на дому без лицензии: штраф [КоАП ст. 165 ч. 8].", "276^11")
    assert not _warned(con, "Туры без лицензии: штраф [КоАП ст. 165 ч. 8].", "276^11")


def test_cli_shows_criminal_article(con, capsys):
    cli.main(["article", "KoAP", "185^4"])
    assert "рядом УК ст. 244^4 ч. 1: такое же нарушение после наказания" in capsys.readouterr().out
    cli.main(["search", "какой штраф за езду пьяным", "--lang", "ru"])
    assert "рядом УК ст. 261^1" in capsys.readouterr().out
