"""Узбекская нормализация и определение языка (15.12.2026)."""
from src.core.knowledge.normalize import detect_language, normalize
from src.core.retrieval.search import synonym_phrases


def test_oʻ_and_gʻ_do_not_split_words():
    # FTS5 режет слово на апострофе и «_»: o' и g' должны остаться внутри одного слова
    assert len(normalize("to'xtatdi", "uz").split()) == 1
    assert len(normalize("so‘roq", "uz").split()) == 1
    assert normalize("ma'muriy", "uz") == normalize("маъмурий", "uz")
    assert normalize("Сўроқ", "uz") == normalize("So'roq", "uz")


def test_uz_cyrillic_without_special_letters():
    assert detect_language("Жиноий жавобгарлик неча ёшдан бошланади?") == "uz"
    assert detect_language("Мени маъмурий ушлаб туришди. Неча соат ушлаб туришлари мумкин?") == "uz"
    for q in ["Объясните, какой штраф за подъезд к дому", "Что делать, если инспектор не представился?",
              "Сколько дней дают на оплату штрафа?", "Меня второй раз поймали пьяным за рулём."]:
        assert detect_language(q) == "ru", q


def test_uz_synonyms_any_script():
    assert "transport vositasi" in synonym_phrases("Mashina haydab ketayotib", "uz")
    assert "mastlik holatida" in synonym_phrases("Маст ҳолда машина ҳайдаганлик", "uz")


def test_prok_citation_alias():
    from src.core.verifier.citations import CITE_RE, CODE_ALIASES
    m = CITE_RE.search("[ЗОП ст. 7 ч. 1]")
    assert m and CODE_ALIASES[m.group("code").lower()] == "PROK"
