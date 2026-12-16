"""Оценка поиска норм агентом (модель + search/toc) по эталонам.

  python -X utf8 scripts/eval_norm_finding.py work/norm_eval/<файл>.json
Файл: {"gold-0139": ["KoAP 110", ...]}. Считается: нужная статья первой (top1) и среди выбранных (any).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    got = json.loads(Path(sys.argv[1]).read_text("utf-8"))
    gold = {r["id"]: r for r in map(json.loads, (ROOT / "agents/legal/gold/gold.jsonl").read_text("utf-8").splitlines()) if r}
    top1 = anyhit = 0
    for gid, arts in got.items():
        exp = {e.split(":")[0] for e in gold[gid]["expected_citations"]}
        arts = [a.replace("ст. ", "").strip() for a in arts]
        t = bool(arts) and arts[0] in exp
        a = any(x in exp for x in arts)
        top1 += t
        anyhit += a
        if not a:
            print(f"{gid}: ждали {sorted(exp)}, выбрал {arts}")
    print(f"нужная статья первой: {top1}/{len(got)}; среди выбранных: {anyhit}/{len(got)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
