"""Случаи (PLATFORM.md, раздел 10.1, п. 2) из ответов на эталоны: learning/cases/<id>.json.

  python -X utf8 scripts/build_cases.py outbox/gold_test outbox/gold_dev
Для каждого ответа <id>.<lang>.md: вопрос из эталона (в эталонах нет персональных данных),
нормы, на которые сослался ответ, строки с [?] (чего агент не нашёл), итог проверки ссылок.
Агент перед ответом ищет похожие случаи: `grep -ril <слово> learning/cases`.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.core.anonymize import anonymize  # noqa: E402
from src.core.knowledge import store  # noqa: E402
from src.core.verifier.citations import check_answer  # noqa: E402

OUT = ROOT / "learning/cases"


def main(folders: list[str]) -> int:
    gold = {}
    for line in (ROOT / "agents/legal/gold/gold.jsonl").read_text("utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            gold[r["id"]] = r
    con = store.connect(ROOT / store.DEFAULT_DB)
    OUT.mkdir(parents=True, exist_ok=True)
    n = 0
    for folder in folders:
        for f in sorted((ROOT / folder).glob("*.md")):
            gid = f.name.split(".")[0]
            if gid not in gold:
                continue
            r, text = gold[gid], f.read_text("utf-8")
            res = check_answer(con, text, quote_language=r["lang"])
            cites = sorted({f"{c['code']} {c['article']}" + (f":{c['part']}" if c["part"] else "") for c in res.citations})
            gaps = []
            for line in text.splitlines():
                if "[?]" in line:
                    s = re.sub(r"\s+", " ", line).strip(" -*#")
                    gaps.append(anonymize(s[:200]).text)
            case = {"id": f"case-{gid}", "gold_id": gid, "lang": r["lang"], "origin": r["origin"],
                    "split": r["split"], "risk": r["risk"], "question": anonymize(r["question"]).text,
                    "answer_file": str(f.relative_to(ROOT)).replace("\\", "/"),
                    "sources_used": cites, "gaps_marked_unknown": gaps[:8],
                    "verification": {"deterministic": "ПРОЙДЕНО" if res.ok else "ОШИБКИ", "specialist": "нет"},
                    "owner_feedback": None}
            (OUT / f"{gid}.json").write_text(json.dumps(case, ensure_ascii=False, indent=1) + "\n", "utf-8")
            n += 1
    print(f"случаев записано: {n} в {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:] or ["outbox/gold_test", "outbox/gold_dev"]))
