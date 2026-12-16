"""Опыт агента (L5): уроки, кандидаты в образцы, кривая обучения."""
import csv
import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def test_lessons_format():
    for line in (ROOT / "learning/lessons/legal.jsonl").read_text("utf-8").splitlines():
        r = json.loads(line)
        assert {"date", "cause", "lesson", "fix", "level"} <= r.keys()
        assert r["level"] in {"A", "B", "C"}


def test_example_candidates_exist_and_not_approved():
    data = yaml.safe_load((ROOT / "agents/legal/examples/candidates.yaml").read_text("utf-8"))
    for c in data["candidates"]:
        assert (ROOT / c["file"]).exists(), c["file"]
        assert c["approved_owner"] is False and c["approved_specialist"] is False


def test_learning_curve_columns():
    rows = list(csv.DictReader((ROOT / "reports/learning_curve.csv").open(encoding="utf-8")))
    assert rows and all(r["agent"] in {"legal", "finance"} and r["split"] in {"train", "dev", "test"} for r in rows)
