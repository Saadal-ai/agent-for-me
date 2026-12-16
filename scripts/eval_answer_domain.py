"""Отрасль по процитированным нормам готовых ответов против разметки tests/router_gold (только агент legal).
Запуск: .venv/bin/python -X utf8 scripts/eval_answer_domain.py [папки outbox ...]"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.core.conductor import domain_from_answer  # noqa: E402


def main(dirs: list[str]) -> int:
    gold = {}
    for line in (ROOT / "tests/router_gold/router_gold.jsonl").read_text("utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            gold[r["id"].removeprefix("r-")] = r
    for d in dirs:
        ok = n = 0
        for f in sorted((ROOT / "outbox" / d).glob("*.md")):
            g = gold.get(f.name.split(".")[0])
            if not g or g["agent"] != "legal":
                continue
            dom, votes = domain_from_answer(f.read_text("utf-8"))
            n += 1
            ok += dom == g["domain"]
            if dom != g["domain"]:
                print(f"  {f.name}: ждали {g['domain']}, по ссылкам {dom} {votes}")
        print(f"{d}: {ok}/{n}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:] or ["gold_dev", "gold_test", "gold_test2"]))
