"""Кривая обучения (PLATFORM.md, раздел 10.2, шаг 6): одна строка на прогон в reports/learning_curve.csv.

  python -X utf8 scripts/learning_curve.py --split test --answers outbox/gold_test \\
      [--origin upk,uk] [--verifier reports/eval_test_verifier_2026-12-15.json] [--note "..."] [--dry-run]

Код считает сам: ответы, проверку ссылок (итог), полноту ожидаемых норм, поиск k=8 по сырому вопросу,
долю «прошли check с первого раза» (из файлов _firstcheck*.txt в папке ответов).
Из отчёта verifier берутся pass, distorted, must_say (summary). Test (holdout) только для оценки.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.core.knowledge import store  # noqa: E402
from src.core.retrieval.search import search  # noqa: E402
from src.core.verifier.citations import check_answer  # noqa: E402

CSV = ROOT / "reports/learning_curve.csv"
FIELDS = ["date", "agent", "split", "scope", "questions", "answers", "check_first", "check_final",
          "norm_recall", "search_k8", "verifier_pass", "distorted", "must_say", "note"]


def first_checks(folder: Path) -> dict[str, bool]:
    res: dict[str, bool] = {}
    for f in folder.glob("_firstcheck*.txt"):
        for line in f.read_text("utf-8").splitlines():
            parts = line.split()
            if len(parts) >= 2:
                res[parts[0]] = parts[1].upper().startswith("PASS")
    return res


def measure(split: str, answers: Path, origins: set[str] | None) -> dict:
    recs = [json.loads(x) for x in (ROOT / "agents/legal/gold/gold.jsonl").read_text("utf-8").splitlines() if x.strip()]
    recs = [r for r in recs if r["split"] == split and (not origins or r["origin"] in origins)]
    con = store.connect(ROOT / store.DEFAULT_DB)
    fc = first_checks(answers)
    n_ans = n_ok = hit = total = s_hit = fc_n = fc_ok = 0
    for r in recs:
        got = {(x["code"], x["article"]) for x in search(con, r["question"], language=r["lang"], k=8)}
        exp_art = {(c.split()[0], c.split()[1].split(":")[0]) for c in r["expected_citations"]}
        s_hit += bool(got & exp_art)
        f = answers / f"{r['id']}.{r['lang']}.md"
        if not f.exists():
            continue
        n_ans += 1
        res = check_answer(con, f.read_text("utf-8"), quote_language=r["lang"])
        n_ok += res.ok
        cited = {(c["code"], c["article"], int(c["part"])) for c in res.citations if c["part"]}
        for c in r["expected_citations"]:
            code, rest = c.split(" ", 1)
            art, part = rest.split(":")
            hit += (code, art, int(part)) in cited
            total += 1
        if r["id"] in fc:
            fc_n += 1
            fc_ok += fc[r["id"]]
    return {"questions": len(recs), "answers": n_ans, "check_first": f"{fc_ok}/{fc_n}" if fc_n else "",
            "check_final": f"{n_ok}/{n_ans}", "norm_recall": f"{hit}/{total}", "search_k8": f"{s_hit}/{len(recs)}"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", required=True)
    ap.add_argument("--answers", required=True)
    ap.add_argument("--origin", default="")
    ap.add_argument("--verifier", default="")
    ap.add_argument("--note", default="")
    ap.add_argument("--date", default=dt.date.today().isoformat())
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    origins = set(a.origin.split(",")) if a.origin else None
    row = {"date": a.date, "agent": "legal", "split": a.split, "scope": a.origin or "all", "note": a.note}
    row.update(measure(a.split, ROOT / a.answers, origins))
    if a.verifier:
        s = json.loads((ROOT / a.verifier).read_text("utf-8")).get("summary", {})
        row["verifier_pass"] = s.get("verdict_pass", "")
        row["distorted"] = s.get("distorted", "")
        row["must_say"] = s.get("must_say", "")
    print(row)
    if not a.dry_run:
        new = not CSV.exists()
        with CSV.open("a", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=FIELDS)
            if new:
                w.writeheader()
            w.writerow({k: row.get(k, "") for k in FIELDS})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
