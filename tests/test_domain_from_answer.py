from src.core.conductor import domain_from_answer
from src.transport.telegram_logic import answered_domain


def test_first_citation_weighs_more():
    dom, votes = domain_from_answer("Главное [УК ст. 168 ч. 1]. Также [КоАП ст. 61 ч. 1].")
    assert dom == "criminal" and votes["criminal"] > votes["admin"]


def test_majority_wins_over_first():
    dom, _ = domain_from_answer("[КоАП ст. 183] ... [УПК ст. 20 ч. 2] [УК ст. 25] [УПК ст. 46]")
    assert dom == "criminal"


def test_no_citations():
    assert domain_from_answer("без ссылок") == (None, {})
    assert domain_from_answer("[НСБУ5 п. 39 ч. 2]") == (None, {})


def test_answered_domain_marks_mismatch():
    task = {"id": "t1", "route": {"domain": "admin"}}
    assert answered_domain(task, "[ТК ст. 78 ч. 1]") == {"answered_domain": "labor", "route_mismatch": True}
    assert answered_domain(task, "текст") == {}
