"""Записать одну настройку в .env, не печатая значение.

  echo значение | .venv\\Scripts\\python.exe -X utf8 scripts\\env_set.py KEY
Значение читается из stdin (не из командной строки). Если .env нет, он создаётся из .env.example.
"""
from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.transport.telegram_logic import update_dotenv  # noqa: E402

ALLOWED = {"TGCLOUD_TOKEN", "TELEGRAM_BOT_TOKEN", "TELEGRAM_OWNER_ID", "TELEGRAM_ALLOWED_USERNAMES", "TELEGRAM_ALLOWED_IDS",
           "CLAUDE_CLI"}


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] not in ALLOWED:
        print("Ключ один из: " + ", ".join(sorted(ALLOWED)))
        return 2
    key = sys.argv[1]
    value = sys.stdin.read().strip()
    if not value or re.search(r"[\r\n]", value):
        print("Пустое или многострочное значение, ничего не записано")
        return 2
    target = ROOT / ".env"
    if not target.exists():
        shutil.copyfile(ROOT / ".env.example", target)
    update_dotenv(target, key, value)
    print(f"{key}: записано ({len(value)} символов)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
