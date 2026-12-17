"""Набор реальных вопросов владельца (PLATFORM.md, раздел 10; решение 17.12.2026).

Эталоны в agents/*/gold почти все написаны самим агентом. Реальные вопросы из Telegram собираются
в learning/live/live.jsonl (вопрос уже обезличен при постановке в очередь, здесь обезличивается ещё раз)
и регулярно перепроверяются кодом по текущей базе: ссылки и цитаты, «не проверял», вердикт проверяющего,
ошибка дирижёра. Без модели.
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from .anonymize import anonymize

LIVE = Path("learning") / "live" / "live.jsonl"
REPORT = Path("reports") / "live_quality.md"


def _load(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text("utf-8").splitlines() if line.strip()]


def entry_from_task(task: dict) -> dict | None:
    if task.get("kind", "question") != "question" or task.get("status") != "done":
        return None
    route = task.get("route") or {}
    return {
        "id": task["id"],
        "date": (task.get("created") or "")[:10],
        "source": task.get("source", "telegram"),
        "agent": task.get("agent") or "legal",
        "language": route.get("language") or "ru",
        "question": anonymize(task.get("question") or "").text,
        "route_domain": route.get("domain"),
        "answered_domain": task.get("answered_domain"),
        "route_mismatch": task.get("route_mismatch"),
        "verification": task.get("verification"),
        "answer_file": f"outbox/{task['id']}.md",
    }


def collect(root: Path) -> tuple[int, int]:
    """Добавляет новые выполненные задачи из work/done в набор. Возвращает (новых, всего)."""
    path = root / LIVE
    items = _load(path)
    seen = {e["id"] for e in items}
    new = 0
    for f in sorted((root / "work" / "done").glob("*.json")):
        try:
            task = json.loads(f.read_text("utf-8"))
        except (OSError, ValueError):
            continue
        e = entry_from_task(task)
        if e and e["id"] not in seen:
            items.append(e)
            seen.add(e["id"])
            new += 1
    if new:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in items), "utf-8")
    return new, len(items)


def recheck(root: Path, con) -> dict:
    """Перепроверка сохранённых ответов кодом по текущей базе (законы меняются, ответ мог устареть)."""
    from .verifier.citations import check_answer
    stats = Counter()
    problems = []
    for e in _load(root / LIVE):
        stats["total"] += 1
        ver = (e.get("verification") or {}).get("verifier", "missing")
        stats[f"verifier_{ver}"] += 1
        if e.get("route_mismatch"):
            stats["route_mismatch"] += 1
        f = root / e["answer_file"]
        if not f.exists():
            stats["no_answer_file"] += 1
            continue
        res = check_answer(con, f.read_text("utf-8"), quote_language="uz" if e.get("language") == "uz" else "ru")
        if res.ok:
            stats["check_pass"] += 1
        else:
            stats["check_fail"] += 1
            problems.append({"id": e["id"], "question": e["question"][:100], "errors": res.errors[:3]})
        if ver != "pass" and len(problems) < 50 and not any(p["id"] == e["id"] for p in problems):
            problems.append({"id": e["id"], "question": e["question"][:100], "errors": [f"verifier: {ver}"]})
    return {"stats": dict(stats), "problems": problems}


def report_text(result: dict, date: str) -> str:
    s = result["stats"]
    n = s.get("total", 0)
    lines = [f"# Качество живых ответов ({date})", "",
             f"Вопросов из Telegram: {n}.",
             f"- Проверка ссылок кодом по текущей базе: прошли {s.get('check_pass', 0)}, "
             f"не прошли {s.get('check_fail', 0)}, нет файла ответа {s.get('no_answer_file', 0)}.",
             f"- Смысловая проверка: pass {s.get('verifier_pass', 0)}, fail {s.get('verifier_fail', 0)}, "
             f"не было {s.get('verifier_missing', 0)}.",
             f"- Дирижёр ошибся с отраслью: {s.get('route_mismatch', 0)}.", ""]
    if result["problems"]:
        lines += ["## Разобрать", ""]
        for p in result["problems"]:
            lines.append(f"- {p['id']}: {p['question']}")
            lines += [f"  - {err}" for err in p["errors"]]
    else:
        lines.append("Замечаний нет.")
    return "\n".join(lines) + "\n"


def summary_text(result: dict) -> str:
    s = result["stats"]
    return (f"Живые ответы: {s.get('total', 0)}. Ссылки по текущей базе: ок {s.get('check_pass', 0)}, "
            f"ошибки {s.get('check_fail', 0)}. Смысловая проверка: pass {s.get('verifier_pass', 0)}, "
            f"fail {s.get('verifier_fail', 0)}, не было {s.get('verifier_missing', 0)}. "
            f"Ошибок дирижёра: {s.get('route_mismatch', 0)}. Подробно: reports/live_quality.md")
