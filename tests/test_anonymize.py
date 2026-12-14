"""anonymize: персональные данные вырезаются, нормы, суммы и даты остаются (CLAUDE.md, раздел 3)."""
import pytest

from src.core.anonymize import anonymize, contains_pd, scrub_tree

POSITIVE = [
    ("Меня остановил инспектор Каримов А.Б.", "инспектор [ФИО]", "Каримов"),
    ("ул. Навои, д. 5, кв. 12", "[АДРЕС]", "Навои"),
    ("телефон +998 90 123-45-67", "[ТЕЛЕФОН]", "123"),
    ("мой номер 33 456 78 90", "[ТЕЛЕФОН]", "456"),
    ("Гражданин Иванов Иван Иванович", "[ФИО]", "Иванович"),
    ("паспорт AA 1234567", "[ДОКУМЕНТ]", "1234567"),
    ("ID-карта AD1234567", "[ДОКУМЕНТ]", "1234567"),
    ("паспорт АБ 1234567", "[ДОКУМЕНТ]", "1234567"),
    ("ПИНФЛ 31234567890123", "[ПИНФЛ]", "3123"),
    ("Meni inspektor Aliyev Vali to'xtatdi", "inspektor [ФИО]", "Aliyev"),
    ("Navoiy ko'chasi, 5-uy, 12-xonadon", "[АДРЕС]", "Navoiy"),
    ("Наврўз маҳалласи, 7-уй", "[АДРЕС]", "Наврўз"),
    ("Каримов Анвар Рустам ўғли", "[ФИО]", "Анвар"),
    ("Saidov Jasur o‘g‘li yozdi", "[ФИО]", "Jasur"),
    ("Karimova Nilufar qizi", "[ФИО]", "Nilufar"),
    ("машина 01 A 123 BC", "[ГОСНОМЕР]", "123"),
    ("машина 10 123 ABC", "[ГОСНОМЕР]", "ABC"),
    ("карта 8600 1234 5678 9012", "[КАРТА]", "8600"),
    ("почта test.user@mail.uz", "[EMAIL]", "mail.uz"),
    ("Протокол составил С.П. Иванов", "[ФИО]", "Иванов"),
    ("свидетель Петров", "свидетель [ФИО]", "Петров"),
    ("Меня зовут Анвар", "зовут [ФИО]", "Анвар"),
    ("Mening ismi Jasur", "ismi [ФИО]", "Jasur"),
    ("Rahimov Botir yozdi", "[ФИО]", "Botir"),
    ("инспектору Юсупову", "инспектору [ФИО]", "Юсупову"),
]


@pytest.mark.parametrize("text,expect,gone", POSITIVE)
def test_personal_data_removed(text, expect, gone):
    res = anonymize(text)
    assert expect in res.text, res.text
    assert gone not in res.text, res.text
    assert res.changed


NEGATIVE = [
    "Штраф 440 000 сум по [КоАП ст. 128^3 ч. 4], оплатить до 14.12.2026.",
    "Указ УП-115 от 23.06.2026, п. 3 «б» (ii): БРВ 440 000 сум с 01.09.2026.",
    "[MJtK 128^3-modda 4-qism (uz)] bo'yicha jarima 440 000 so'm; [ЙҲҚ 78-банд 2-қисм (uz)]",
    "Инспектор остановил меня и попросил документы.",
    "Постановление Кабинета Министров Республики Узбекистан № 172 от 12.04.2022.",
    "Закон «Об органах внутренних дел» от 16.09.2016 № ЗРУ-407, ст. 23 ч. 21.",
    "Скорость 60 км/ч в Ташкенте, Нукусе, областных и районных центрах [ПДД п. 78 ч. 2].",
    "Сотрудник органов внутренних дел вправе проверять документы [ОВД ст. 17 ч. 27].",
    "Ichki ishlar organlari xodimi hujjatlarni tekshirishga haqli.",
    "Не проверено специалистом. Mutaxassis tomonidan tekshirilmagan.",
    "Срок 10 суток, 15 дней, 2 месяца; штраф от 50 до 100 БРВ.",
    "Уголовно-процессуальный кодекс, статья 226 часть 3, задержание до 72 часов.",
    "Иностранный гражданин Республики Узбекистан и инспектор Республики Каракалпакстан.",
    "сотрудник Государственной налоговой службы; O'zbekiston Respublikasi fuqarosi",
]


@pytest.mark.parametrize("text", NEGATIVE)
def test_legal_text_untouched(text):
    res = anonymize(text)
    assert res.text == text, res.text
    assert not contains_pd(text)


def test_scrub_tree_fixes_learning_but_skips(tmp_path):
    (tmp_path / "cases").mkdir()
    (tmp_path / "keep").mkdir()
    a = tmp_path / "cases" / "c1.md"
    a.write_text("Владелец: инспектор Каримов, тел. +998901234567", "utf-8")
    b = tmp_path / "keep" / "k.md"
    b.write_text("инспектор Каримов", "utf-8")
    (tmp_path / "cases" / "pic.png").write_bytes(b"\x89PNG")
    out = scrub_tree(tmp_path, skip=("keep",))
    assert list(out) == [str(a)]
    assert "Каримов" not in a.read_text("utf-8") and "[ТЕЛЕФОН]" in a.read_text("utf-8")
    assert "Каримов" in b.read_text("utf-8")
    assert scrub_tree(tmp_path, skip=("keep",)) == {}  # повторно нечего чистить


def test_scrub_tree_check_only(tmp_path):
    a = tmp_path / "x.md"
    a.write_text("ПИНФЛ 31234567890123", "utf-8")
    assert scrub_tree(tmp_path, fix=False) == {str(a): {"ПИНФЛ": 1}}
    assert "3123" in a.read_text("utf-8")
