"""Реальные вопросы из Telegram: собрать в learning/live/live.jsonl и перепроверить по текущей базе.

  python -X utf8 scripts/live_quality.py            собрать новые и перепроверить, отчёт reports/live_quality.md
  python -X utf8 scripts/live_quality.py --collect  только собрать

В Telegram то же самое: /quality. Без модели и без сети.
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.core import live_set  # noqa: E402
from src.core.knowledge import store  # noqa: E402


def run(root: Path = ROOT, *, collect_only: bool = False) -> str:
    new, total = live_set.collect(root)
    if collect_only:
        return f"Новых вопросов: {new}, всего {total}."
    db = root / store.DEFAULT_DB
    if not db.exists():
        return f"Новых вопросов: {new}, всего {total}. Базы законов нет: python -X utf8 scripts/load_lexuz.py"
    con = store.connect(db)
    try:
        result = live_set.recheck(root, con)
    finally:
        con.close()
    out = root / live_set.REPORT
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(live_set.report_text(result, dt.date.today().isoformat()), "utf-8")
    return f"Новых вопросов: {new}. " + live_set.summary_text(result)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--collect", action="store_true")
    args = ap.parse_args()
    print(run(collect_only=args.collect))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
