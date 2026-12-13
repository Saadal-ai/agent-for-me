"""PreToolUse-хук: файловые инструменты работают только внутри рабочей папки (CLAUDE.md, раздел 3).
Код выхода 2 блокирует вызов, причина уходит в stderr и видна Claude."""
import json
import os
import sys
from pathlib import Path

data = json.load(sys.stdin)
inp = data.get("tool_input", {}) or {}
root = Path(os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or ".").resolve()
for key in ("file_path", "path", "notebook_path"):
    val = inp.get(key)
    if not val:
        continue
    p = Path(val)
    p = (root / p if not p.is_absolute() else p).resolve()
    if p != root and root not in p.parents:
        print(f"Заблокировано: {p} вне рабочей папки {root}", file=sys.stderr)
        sys.exit(2)
    if p.name == ".env":
        print("Заблокировано: .env содержит секреты", file=sys.stderr)
        sys.exit(2)
sys.exit(0)
