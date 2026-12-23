"""Пункты договора или другого документа, который владелец прислал на разбор (CLAUDE.md, раздел 4, п. 2).

Текст документа читает только «читатель» (work/docs/<task_id>/NNN.json). Здесь его результат проверяется кодом:
схема, дословность цитат по исходному куску, персональные данные, подозрения на внедрённые инструкции.
Юридический агент работает с итогом work/docs/<task_id>/points.json, а не с исходным текстом.
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

from .anonymize import anonymize

MAX_POINTS = 30
FIELDS = {"ref": 60, "topic": 100, "text": 600, "quote": 300}


def _flat(s: str) -> str:
    """Для сравнения цитаты с источником: без меток страниц, регистра, видов кавычек и переносов."""
    s = re.sub(r"\[стр\. \d+\]", " ", s)
    s = re.sub(r"[«»“”„\"]", '"', s).replace("\u00ad", "")
    return re.sub(r"\s+", " ", s).strip().lower()


def validate_point(p) -> str | None:
    if not isinstance(p, dict):
        return "пункт не объект"
    extra = set(p) - set(FIELDS) - {"page"}
    if extra:
        return f"лишние поля {sorted(extra)}"
    for k, n in FIELDS.items():
        v = p.get(k, "")
        if not isinstance(v, str) or (k == "text" and not v.strip()):
            return f"поле {k} не строка или пустое"
        if len(v) > n:
            return f"поле {k} длиннее {n}"
    page = p.get("page")
    if page is not None and (not isinstance(page, int) or isinstance(page, bool)):
        return "page не число"
    return None


def process(root: Path, task_id: str) -> dict:
    task_file = next((p for p in [root / "work/queue" / f"{task_id}.json", root / "work/done" / f"{task_id}.json"]
                      if p.exists()), None)
    if not task_file:
        raise FileNotFoundError(f"нет задачи {task_id}")
    task = json.loads(task_file.read_text("utf-8"))
    if task.get("kind") != "document":
        raise ValueError(f"задача {task_id} не о документе")
    folder = root / "work" / "docs" / task_id
    folder.mkdir(parents=True, exist_ok=True)
    points, rejected, unread, injections = [], [], [], 0
    for n, chunk in enumerate(task["chunks"], 1):
        name = f"{n:03d}.json"
        try:
            data = json.loads((folder / name).read_text("utf-8"))
        except (OSError, ValueError):
            unread.append({"chunk": n, "pages": chunk["pages"], "why": "читатель не дал результата"})
            continue
        if not isinstance(data, dict) or not isinstance(data.get("points"), list):
            unread.append({"chunk": n, "pages": chunk["pages"], "why": "результат не по схеме"})
            continue
        if data.get("injection_suspected"):
            injections += 1
            quote = anonymize(str(data.get("injection_quote", ""))[:300].replace("\n", " ")).text
            log = root / "logs" / "injection_attempts.md"
            log.parent.mkdir(parents=True, exist_ok=True)
            with log.open("a", encoding="utf-8") as fh:
                fh.write(f"- {datetime.now():%Y-%m-%d %H:%M} документ {task_id}, {name}: {quote}\n")
            unread.append({"chunk": n, "pages": chunk["pages"], "why": "подозрение на внедрённые инструкции"})
            continue
        source = _flat((root / chunk["file"]).read_text("utf-8"))
        if len(data["points"]) > MAX_POINTS:
            rejected.append(f"{name}: пунктов {len(data['points'])}, взяты первые {MAX_POINTS}")
        for i, p in enumerate(data["points"][:MAX_POINTS], 1):
            why = validate_point(p)
            if why:
                rejected.append(f"{name}#{i}: {why}")
                continue
            quote = p.get("quote", "")
            exact = bool(quote.strip()) and _flat(quote) in source
            clean = {k: anonymize(p.get(k, "")).text for k in FIELDS}
            if not exact:
                clean["quote"] = ""
            points.append(clean | {"page": p.get("page"), "quote_exact": exact})
        if not data["points"]:
            unread.append({"chunk": n, "pages": chunk["pages"], "why": "читатель не нашёл пунктов"})
    result = {"task_id": task_id, "points": points, "unread": unread, "rejected": rejected}
    (folder / "points.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), "utf-8")
    return result | {"injections": injections}
