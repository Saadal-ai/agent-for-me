"""Справочник практических фактов (knowledge/reference/practical_facts.yaml): телефоны, куда обращаться.

В ответе называется только факт с verified: true и с источником; непроверенный факт выводится с пометкой,
чтобы агент не назвал его как установленный (урок 17.12.2026: «номер дежурной части не называю»).
"""
from __future__ import annotations

from pathlib import Path

import yaml

FACTS = Path(__file__).resolve().parents[3] / "knowledge" / "reference" / "practical_facts.yaml"


def load(path: Path = FACTS) -> list[dict]:
    data = yaml.safe_load(path.read_text("utf-8")) or {}
    return data.get("facts") or []


def find(query: str = "", path: Path = FACTS) -> list[dict]:
    q = (query or "").lower().strip()
    out = []
    for f in load(path):
        hay = " ".join([f.get("topic", ""), f.get("text_ru", ""), " ".join(map(str, f.get("keywords") or []))]).lower()
        if not q or any(w in hay for w in q.split()):
            out.append(f)
    return out


def format_fact(f: dict) -> str:
    mark = "ПРОВЕРЕНО" if f.get("verified") else "[?] НЕ ПРОВЕРЕНО: как факт не называть"
    lines = [f"{f['key']}: {f.get('text_ru', '')}  ({mark})", f"  источник: {f.get('source', '')}"]
    if f.get("scope"):
        lines.append(f"  ограничение: {f['scope']}")
    return "\n".join(lines)
