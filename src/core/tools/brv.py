"""БРВ на дату и пересчёт штрафа в сумы (LEGAL_AGENT_SPEC.md, раздел 2).

Значения берутся только из knowledge/reference/brv_history.csv. Строки с verified=false
возвращаются с предупреждением: их нужно сверить с официальным актом.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date
from pathlib import Path

DEFAULT_CSV = Path("knowledge/reference/brv_history.csv")


@dataclass
class BRV:
    value: int
    valid_from: date
    basis: str
    source_url: str
    verified: bool


def _parse_date(s: str) -> date:
    s = s.strip()
    if "-" in s:  # ISO: 2026-12-16
        y, m, d = s.split("-")
    else:
        d, m, y = s.split(".")
    return date(int(y), int(m), int(d))


def load(path: Path = DEFAULT_CSV) -> list[BRV]:
    rows = []
    with open(path, encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            rows.append(BRV(int(r["value"]), _parse_date(r["valid_from"]), r["basis"], r["source_url"],
                            r["verified"].strip().lower() == "true"))
    rows.sort(key=lambda b: b.valid_from)
    return rows


def brv_on(day: date, rows: list[BRV] | None = None) -> BRV:
    rows = rows if rows is not None else load()
    found = [b for b in rows if b.valid_from <= day]
    if not found:
        raise LookupError(f"нет значения БРВ на {day:%d.%m.%Y}")
    return found[-1]


def fine_in_sum(multiple: float, day: date, rows: list[BRV] | None = None) -> tuple[int, BRV]:
    b = brv_on(day, rows)
    return round(multiple * b.value), b
