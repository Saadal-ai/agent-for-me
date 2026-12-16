from src.core.retrieval.search import synonym_phrases, SYNONYMS_RU


def test_negated_key_survives_stopwords():
    # «не» стоп-слово, но ключ «не исполн» должен срабатывать: синонимы ищутся до удаления стоп-слов
    assert SYNONYMS_RU["не исполн"] in synonym_phrases("Постановление так и не исполнили", "ru")


def test_uz_cyrillic_key_matches_latin():
    assert any("javobgarlikka" in p for p in synonym_phrases("Жиноий жавобгарлик неча ёшдан бошланади?", "uz"))
