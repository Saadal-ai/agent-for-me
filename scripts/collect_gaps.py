"""Пробелы базы из отчётов проверки → reports/gaps.md (вход исследовательского агента). Без модели.

  python -X utf8 scripts/collect_gaps.py
Берёт из reports/eval_*verifier*.json строки issues, начинающиеся с «не найдено в базе».
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def collect(root: Path) -> dict[str, list[str]]:
    gaps: dict[str, list[str]] = {}
    for p in sorted((root / "reports").glob("eval_*verifier*.json")):
        data = json.loads(p.read_text("utf-8"))
        for issue in data.get("issues", []):
            m = re.match(r"\s*не найдено в базе:\s*(.+)", issue, re.I)
            if not m:
                continue
            for item in re.split(r",\s*(?![^()]*\))", m.group(1)):
                item = item.strip(" .")
                if item:
                    gaps.setdefault(item, []).append(p.name)
    return gaps


def main() -> int:
    gaps = collect(ROOT)
    lines = ["# Пробелы базы (собрано из отчётов проверки)", "",
             "Сгенерировано scripts/collect_gaps.py. Вход для субагента research.", ""]
    for g, srcs in sorted(gaps.items()):
        lines.append(f"- {g} (отчёты: {', '.join(sorted(set(srcs)))})")
    out = ROOT / "reports" / "gaps.md"
    old = out.read_text("utf-8") if out.exists() else ""
    done = old[old.index("## Разобрано"):] if "## Разобрано" in old else ""  # ручные разборы не теряем
    out.write_text("\n".join(lines) + "\n" + ("\n" + done if done else ""), "utf-8")
    print(f"пробелов: {len(gaps)} → reports/gaps.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
