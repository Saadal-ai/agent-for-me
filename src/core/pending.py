"""Принятые, но ещё не внесённые в текст акта изменения (knowledge/reference/pending_changes.yaml)."""
from __future__ import annotations

from pathlib import Path

import yaml

PENDING = Path("knowledge/reference/pending_changes.yaml")


def pending_for(code: str, article: str | None = None, path: Path = PENDING, language: str | None = None) -> list[dict]:
    """Изменения акта. С language: только те, которых нет в тексте базы на этом языке
    (поле incorporated_in: языки, в чей текст lex.uz изменение уже внёс; обычно сначала узбекский)."""
    if not path.exists():
        return []
    out = []
    for law in yaml.safe_load(path.read_text("utf-8")) or []:
        if law.get("act") != code or (language and language in (law.get("incorporated_in") or [])):
            continue
        for ch in law.get("changes", []):
            if article is None or str(ch["article"]) == str(article):
                out.append({**ch, "law": law["law"], "source_url": law["source_url"], "in_force": law["in_force"],
                            "incorporated_in": law.get("incorporated_in") or []})
    return out
