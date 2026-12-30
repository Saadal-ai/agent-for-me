"""Главные нормы бытовых тем: таблица, поиск, список для агента."""
import json
from pathlib import Path

import pytest

from src.core.knowledge import store, topic_norms
from src.core.retrieval.search import search

QUESTIONS = json.loads((Path(__file__).resolve().parents[1] / "eval/search_topics/questions.json").read_text("utf-8"))
FIRST = {"maternity": ("SSUP", "2"), "police_refuse": ("OVD", "16"), "police_silent": ("UPK", "329"), "forced_quit": ("TK", "160"),
         "withdraw": ("TK", "160"), "changed_terms": ("TK", "137"), "no_order": ("TK", "170"), "evict_adult": ("ZHK", "32"),
         "lent_money": ("GRK", "735"), "collectors": ("MFO", "37"), "flood": ("GRK", "985"),
         "tenant_out": ("GRK", "615"), "noise": ("KoAP", "192"), "no_alimony": ("SK", "99"),
         "child_access": ("SK", "76"), "divorce_refuse": ("SK", "41"), "split_property": ("SK", "23"),
         "inherit_late": ("GRK", "1145"),
         "neighbor_builds": ("GRK", "212"), "dog": ("GRK", "1002"),  # с 26.12.2026, раньше темы для них не было
         "police_call": ("OVD", "17")}  # с 29.12.2026


@pytest.fixture(scope="module")
def con():
    c = store.connect()
    if not {("OVD", "ru"), ("UPK", "ru"), ("TK", "ru"), ("ZHK", "ru"), ("OBR", "ru"),
            ("GRK", "ru"), ("SK", "ru"), ("KoAP", "ru"), ("MFO", "ru"), ("BTAYNA", "ru"), ("BPOT", "uz"), ("BNORM", "uz"), ("MPLAT", "uz"), ("NTEK", "uz"), ("ARIJ", "uz"), ("NEVZ", "ru")} <= store.loaded_acts(c):
        pytest.skip("законы не загружены")
    return c


def test_table_points_to_real_norms(con):
    for t in topic_norms.load():
        assert 1 <= len(t.norms) <= 4
        for lang in ("ru", "uz"):
            for code, art, part in t.norms:
                if lang == "ru" and code in topic_norms.UZ_ONLY:
                    continue
                assert store.get_part(con, code, art, part, language=lang), (t.what, code, art, part, lang)
        lang = "uz" if t.norms[0][0] in topic_norms.UZ_ONLY else "ru"
        assert t.has in store.get_part(con, *t.norms[0], language=lang)[0]["text"], t.what


@pytest.mark.parametrize("q", [q for q in QUESTIONS if q["topic"] == "none"], ids=lambda q: q["question"][:30])
def test_similar_words_other_topic(q):
    assert topic_norms.for_question(q["question"]) == []


def test_everyday_questions_find_main_norm(con):
    for q in QUESTIONS:
        if q["topic"] != "none":
            found = {(r["code"], r["article"]) for r in search(con, q["question"], language=q["lang"], k=15)}
            want = FIRST[q["topic"]]
            if q["topic"] == "collectors" and "банк" in q["question"].lower() and "мфо" not in q["question"].lower():
                want = ("BPOT", "37")  # звонит банк: правило ЦБ № 3030, а не закон об МФО
            assert want in found or (want == ("TK", "170") and ("TK", "174") in found), q["question"]


def test_shift_length_is_not_changed_terms():
    assert not topic_norms.for_question("Начальник каждый день оставляет нас после смены на два часа. Это законно?")


@pytest.mark.parametrize("q", [
    "Снимаю помещение под парикмахерскую, хозяин велел освободить за неделю",
    "Подал заявление на соседа, следователь не берёт трубку, дали талон",
    "Участковый выдал ордер, 30 дней не могу подойти к жене, не пускает к ребёнку",
])
def test_new_topics_do_not_overreach(q):
    assert not [n for n in topic_norms.for_question(q) if n[0] in ("GRK", "SK", "MFO")]


def test_listing_names_every_topic():
    text = topic_norms.listing()
    assert all(t.what in text for t in topic_norms.load())


# Одиннадцатый слепой замер (26.12.2026): темы, которых не было в таблице
@pytest.mark.parametrize("q, lang, want", [
    ("Живём на съёмной квартире без прописки, участковый грозит штрафом, а хозяин оформлять не хочет", "ru", ("KoAP", "223")),
    ("Сосед занял подвал дома под склад, управляющая велит освободить", "ru", ("ZHK", "124")),
    ("Трудовая книжка потеряна, архив пустой, а в пенсионном не считают стаж", "ru", ("PENS", "12^1")),
    ("Дочку не берут в первый класс, говорят, мест нет и прописка чужая", "ru", ("OBRZ", "9")),
    ("Пришла повестка из военкомата, есть ли отсрочка у заочника", "ru", ("VOIN", "21")),
    ("Batareyalar sovuq, isitish uchun to'lov kelyapti, qayta hisob qilinadimi", "uz", ("KOMU1", "76")),
    ("Машину увёз эвакуатор, на штрафстоянке требуют деньги", "ru", ("STOY", "11")),
    ("Охранник супермаркета полез в мою сумку и держал в подсобке", "ru", ("OHR", "18")),
])
def test_topics_of_eleventh_check(con, q, lang, want):
    if want[0] not in {c for c, _ in store.loaded_acts(con)}:
        pytest.skip("акт не загружен")
    assert want in {(r["code"], r["article"]) for r in search(con, q, language=lang, k=15)}


@pytest.mark.parametrize("q", [
    "Работаю охранником, начальник не платит за ночные смены",
    "Соседи сверху затопили подвал и мою кладовку",
    "Учитель побил ребёнка в первом классе",
])
def test_topics_of_eleventh_check_do_not_overreach(q):
    assert not {n[0] for n in topic_norms.for_question(q)} & {"OHR", "PODV", "SHKOLA"}


# Двенадцатый слепой замер (26.12.2026)
@pytest.mark.parametrize("q, lang, want", [
    ("Мошенники выманили код, с карты списали три миллиона, банк отказывается помогать", "ru", ("UK", "168")),
    ("Klinikada tishimni yomon davolashdi, pulimni qaytarishmayapti", "uz", ("ZPP", "20")),
    ("Сосед строит третий этаж впритык к нашему забору, у нас пошли трещины", "ru", ("GRK", "999")),
    ("Салон выложил моё фото в рекламе без разрешения и не удаляет", "ru", ("REKL", "16")),
    ("Во дворе дочку укусила собака соседа", "ru", ("GRK", "1002")),
    ("Самолёт задержали на десять часов, что должна авиакомпания", "ru", ("GRK", "720")),
    ("Газовики составили акт о пломбе на счётчике и грозят отключить", "ru", ("GRK", "476")),
    ("Заказал куртку через инстаграм, прислали не тот размер, деньги не возвращают", "ru", ("ZPP", "28^1")),
])
def test_topics_of_twelfth_check(con, q, lang, want):
    if want[0] not in {c for c, _ in store.loaded_acts(con)}:
        pytest.skip("акт не загружен")
    assert want in {(r["code"], r["article"]) for r in search(con, q, language=lang, k=15)}


@pytest.mark.parametrize("q, hit", [
    ("Пристав прислал извещение за неоплаченный штраф ГАИ, закроют ли выезд?", True),
    ("MIB kommunal qarz uchun xabar yubordi, mashinamni oladimi?", True),
    ("Ижрочи солиқ қарзи учун уйга келадими?", True),
    ("Муж не платит алименты, пристав молчит, штраф ему будет?", False),
])
def test_simplified_enforcement_topic(q, hit):
    assert (("ISP", "43^1", 2) in topic_norms.for_question(q)) is hit


def test_civil_topics_29_12():
    """Химчистка, поручительство, ошибочный перевод, покупка вещи в залоге (29.12.2026).
    Набор civil5.json написал отдельный агент: до настройки 20/30, после 29/30, ловушек 0."""
    items = json.loads((Path(__file__).resolve().parents[1] / "eval/search_topics/civil5.json").read_text("utf-8"))
    first = {"dry": ("ZPP", "19", 13), "surety": ("GRK", "293", 1), "transfer": ("GRK", "1023", 1),
             "pledge": ("GRK", "393", 1), "medical": ("ZPP", "20", 5)}
    mine = [t for t in topic_norms.load() if t.what.startswith(("химчистка, ателье", "был поручителем", "деньги по ошибке", "купил машину, квартиру"))]
    assert len(mine) == 4
    found = sum(first[q["topic"]] in topic_norms.for_question(q["question"]) or
                (q["topic"] == "medical" and bool(topic_norms.for_question(q["question"])))
                for q in items if q["topic"] != "none")
    traps = sum(any(t.matches(q["question"]) for t in mine) for q in items if q["topic"] == "none")
    assert found >= 27 and traps == 0
