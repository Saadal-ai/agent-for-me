"""Качество живых ответов (17.12.2026): запрет «не проверял», ворота проверки перед отправкой в Telegram."""
import asyncio
import json
from pathlib import Path

from src.core.llm import session_backend
from src.core.verifier.citations import lazy_unknowns
from src.core.verifier.gate import gate, read_verdict


def test_lazy_unknowns_caught():
    text = ("- Не давайте деньги. [?] Уголовный кодекс в этом ответе не проверял.\n"
            "- Льготы не проверялись [?].\n"
            "Muddatni bu savol doirasida tekshirmadim [?].\n")
    errs = lazy_unknowns(text)
    assert len(errs) == 3 and errs[0].startswith("строка 1")


def test_lazy_allows_footer_and_not_in_base():
    text = ("Общая информация · не проверено специалистом\n"
            "Mutaxassis tomonidan tekshirilmagan\n"
            "- Номер дежурной части не проверял: в базе нет справочника телефонов. [?]\n"
            "- Срок я не проверял, акт не загружен в базу. [?]\n")
    assert lazy_unknowns(text) == []


def _verdict(root: Path, tid: str, data) -> None:
    d = root / "work" / "verify"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{tid}.json").write_text(data if isinstance(data, str) else json.dumps(data), "utf-8")


def test_gate_without_verdict_warns(tmp_path):
    out, info = gate(tmp_path, "T1", "Ответ [КоАП ст. 194 ч. 1]")
    assert out.startswith("⚠ Смысловая проверка не выполнена")
    assert info["verifier"] == "missing" and info["check"] == "no_db"


def test_gate_fail_lists_issues(tmp_path):
    _verdict(tmp_path, "T2", {"verdict": "fail", "rounds": 2,
                              "issues": [{"claim": "штраф 5 БРВ", "problem": "искажено: от 5 до 12"}]})
    out, info = gate(tmp_path, "T2", "Ответ")
    assert "замечания (1)" in out and "штраф 5 БРВ: искажено" in out
    assert info["verifier"] == "fail" and info["verifier_issues"] == 1


def test_gate_pass_without_db_adds_nothing(tmp_path):
    _verdict(tmp_path, "T3", {"verdict": "pass", "issues": [], "rounds": 1})
    out, info = gate(tmp_path, "T3", "Ответ")
    assert out == "Ответ" and info["verifier"] == "pass"


def test_gate_uzbek_and_broken_verdict(tmp_path):
    _verdict(tmp_path, "T4", "не json")
    assert read_verdict(tmp_path, "T4") is None
    out, _ = gate(tmp_path, "T4", "Javob", language="uz")
    assert out.startswith("⚠ Mazmun tekshiruvi bajarilmadi")


def test_prompt_requires_verifier_and_verdict_file():
    p = session_backend.build_prompt("T9")
    assert "verifier" in p and "work/verify/T9.json" in p and "не проверял" in p


def test_run_task_applies_gate(tmp_path, monkeypatch):
    q = tmp_path / "work" / "queue"
    q.mkdir(parents=True)
    (q / "T5.json").write_text(json.dumps({"id": "T5", "kind": "question", "agent": "legal",
                                           "route": {"language": "ru"}}), "utf-8")
    (tmp_path / "outbox").mkdir()
    (tmp_path / "outbox" / "T5.md").write_text("Ответ", "utf-8")

    class P:
        returncode = 0

        async def communicate(self):
            return b"", b""

    async def fake_exec(*a, **k):
        return P()

    monkeypatch.setattr(session_backend.asyncio, "create_subprocess_exec", fake_exec)
    res = asyncio.run(session_backend.run_task(tmp_path, "claude", "T5"))
    assert res.ok and res.answer.startswith("⚠ Смысловая проверка не выполнена")
    assert res.verification["verifier"] == "missing"
