"""Метрики ответов агента на эталоны: проверка ссылок и полнота ожидаемых норм.

  python -X utf8 scripts/eval_gold.py --split dev --answers outbox/gold_dev
Ответ на эталон лежит в <answers>/<id>.<lang>.md. Считается детерминированно:
  - check: прошёл ли src.cli check (ни одной выдуманной ссылки или цитаты);
  - recall: доля expected_citations, на которые ответ сослался (код, статья/пункт, часть).
Смысл (must_say, must_flag_unknown) код не проверяет: это работа субагента verifier и юриста.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.core.knowledge import store  # noqa: E402
from src.core.verifier.citations import check_answer  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="dev")
    ap.add_argument("--answers", default="outbox/gold_dev")
    a = ap.parse_args()
    recs = [json.loads(x) for x in (ROOT / "agents/legal/gold/gold.jsonl").read_text("utf-8").splitlines() if x.strip()]
    recs = [r for r in recs if r["split"] == a.split]
    con = store.connect(ROOT / store.DEFAULT_DB)
    n_ok = n_ans = 0
    hit = total = 0
    for r in recs:
        f = ROOT / a.answers / f"{r['id']}.{r['lang']}.md"
        if not f.exists():
            print(f"{r['id']}: нет ответа")
            continue
        n_ans += 1
        res = check_answer(con, f.read_text("utf-8"), quote_language=r["lang"])
        n_ok += res.ok
        cited = {(c["code"], c["article"], int(c["part"])) for c in res.citations if c["part"]}
        exp = []
        for c in r["expected_citations"]:
            code, rest = c.split(" ", 1)
            art, part = rest.split(":")
            exp.append((code, art, int(part)))
        h = sum(e in cited for e in exp)
        hit += h
        total += len(exp)
        miss = [f"{c}:{art}:{p}" for c, art, p in exp if (c, art, p) not in cited]
        print(f"{r['id']}: check {'OK' if res.ok else 'FAIL'}, нормы {h}/{len(exp)}" + (f", не сослался: {miss}" if miss else ""))
    print(f"ИТОГО {a.split}: ответов {n_ans}/{len(recs)}, проверку прошли {n_ok}/{n_ans}, "
          f"полнота ожидаемых норм {hit}/{total} = {hit / total:.0%}" if total else "нет данных")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
