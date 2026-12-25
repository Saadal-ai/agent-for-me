"""Особая статья КоАП вместо общей: таблица, поиск, предупреждение в проверке ответа."""
import pytest

from src.core.knowledge import special_norms, store
from src.core.retrieval.search import search
from src.core.verifier.citations import check_answer


@pytest.fixture(scope="module")
def con():
    c = store.connect()
    if not store.get_part(c, "KoAP", "165", 8):
        pytest.skip("КоАП не загружен")
    return c


def test_table_points_to_fines(con):
    for n in special_norms.load():
        for lang, word in (("ru", "штраф"), ("uz", "жарима")):
            rows = store.get_part(con, "KoAP", n.article, n.part, language=lang)
            assert rows and word in rows[0]["text"], (n.article, n.part, lang)
        for g in n.general:
            assert store.get_part(con, "KoAP", g, 2), g


@pytest.mark.parametrize("q,lang,article", [
    ("таксую без лицензии какой штраф", "ru", "176^3"),
    ("какой штраф если торговать лекарствами с рук", "ru", "165^1"),
    ("бабушка лечит травами как табиб, могут ли наказать без лицензии", "ru", "59^5"),
    ("я психолог без диплома, грозит ли штраф за консультации", "ru", "59^3"),
    ("меняю биткоины знакомым, нужна ли лицензия", "ru", "155^4"),
    ("дома стоит майнер, что будет если поймают", "ru", "155^5"),
    ("взял на работу иностранного рабочего без разрешения, какой штраф", "ru", "49^4"),
    ("штраф за торговлю просроченными продуктами", "ru", "178"),
    ("какой штраф за нарушение правил торговли на базаре", "ru", "168"),
    ("dron uchirsam jarima bormi", "uz", "185^4"),
    ("Уйда мушак сотсам қанча жарима", "uz", "185^1"),
    ("продаю на базаре капли для глаз без документов, пришли с проверкой", "ru", "165^1"),
    ("Ko'chada benzin sotgani uchun bayonnoma tuzishdi", "uz", "164"),
    ("бурим людям скважины без бумаг, говорят за это штрафуют", "ru", "74"),
    ("в цехе 12 работниц, договоров ни с кем нет, сколько штраф", "ru", "175^5"),
])
def test_search_shows_special_article(con, q, lang, article):
    assert ("KoAP", article) in [(h["code"], h["article"]) for h in search(con, q, language=lang, k=8)[:3]]


@pytest.mark.parametrize("q", [
    "таксист не дал сдачу, куда жаловаться",       # тема есть, вопроса о наказании или лицензии нет
    "какой штраф таксисту за остановку",           # ст. 176^3 только про лицензию
    "какой штраф за курение на остановке",
    "оскорбил сосед, какой штраф",
])
def test_no_special_article_for_other_questions(q):
    assert special_norms.for_question(q) == []


def test_check_warns_about_general_article(con):
    answer = "Такси без лицензии. Таксисту нужна карточка. Штраф за такси [КоАП ст. 165 ч. 8]."
    warned = lambda text: [w for w in check_answer(con, text).warnings if "176^3" in w]
    assert warned(answer)
    assert not warned(answer + " [КоАП ст. 176^3 ч. 2]")
    assert not warned("Гиду нужна лицензия, такси закажите отдельно. Штраф [КоАП ст. 165 ч. 8].")
