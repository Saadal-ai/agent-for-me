from src.core.knowledge import xref


def test_extract_ru_and_uz():
    assert xref.extract("предусмотренных статьями 125, 125^1 и 126 Кодекса об административной ответственности", "ru") == [
        ("KoAP", "125"), ("KoAP", "125^1"), ("KoAP", "126")]
    assert xref.extract("в соответствии с пунктом 91 Правил дорожного движения", "ru") == [("PDD", "91")]
    assert xref.extract("Маъмурий жавобгарлик тўғрисидаги кодексининг 128^6-моддасида", "uz") == [("KoAP", "128^6")]
    assert xref.extract("статьей 5 настоящего Кодекса", "ru") == []


def test_inbound_in_memory():
    import sqlite3
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE fragments (code, article, part, language, text)")
    con.execute("INSERT INTO fragments VALUES ('ALKO', '12', 1, 'uz', 'Маъмурий жавобгарлик тўғрисидаги кодекснинг 136-моддаси')")
    assert xref.build(con) == 1
    assert xref.inbound(con, "KoAP", "136") == [("ALKO", "12", 1)]
