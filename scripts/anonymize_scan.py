"""Проверка папок на персональные данные (CLAUDE.md, раздел 3).

  python -X utf8 scripts/anonymize_scan.py          # только отчёт: learning/ и knowledge/ (без законов)
  python -X utf8 scripts/anonymize_scan.py --fix    # заменить найденное метками на месте
Тексты законов (knowledge/laws, knowledge/reference) не трогаются: это официальные публичные акты.
Код выхода 1, если без --fix что-то найдено (для проверок перед коммитом).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.core.anonymize import scrub_tree  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fix", action="store_true")
    a = ap.parse_args()
    found = scrub_tree(ROOT / "learning", fix=a.fix)
    found.update(scrub_tree(ROOT / "knowledge", fix=a.fix, skip=("laws", "reference")))
    for path, kinds in found.items():
        print(Path(path).relative_to(ROOT), ", ".join(f"{k}: {v}" for k, v in kinds.items()))
    print(("Исправлено файлов: " if a.fix else "Файлов с персональными данными: ") + str(len(found)))
    return 1 if found and not a.fix else 0


if __name__ == "__main__":
    raise SystemExit(main())
