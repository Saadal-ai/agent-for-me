"""Проверка готовности на компьютере владельца одной командой (без модели и без сети):
.venv\\Scripts\\python.exe -X utf8 scripts\\doctor.py

Печатает по пунктам «ок» или что сделать. Секреты не печатаются: только «задан / не задан»."""
from __future__ import annotations

import importlib.util
import shutil
import sqlite3
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.transport.telegram_logic import parse_paired, read_dotenv  # noqa: E402

PACKAGES = ["yaml", "snowballstemmer", "aiogram", "pypdf", "truststore"]


def check(root: Path = ROOT) -> list[tuple[bool, str, str]]:
    """Список (ок?, что проверено, что сделать)."""
    out: list[tuple[bool, str, str]] = []
    add = lambda ok, what, fix="": out.append((ok, what, fix))
    add(sys.version_info >= (3, 11), f"Python {sys.version.split()[0]}", "нужен Python 3.11 или новее")
    missing = [p for p in PACKAGES if importlib.util.find_spec(p) is None]
    add(not missing, "пакеты из requirements.txt" + (f" (нет: {', '.join(missing)})" if missing else ""),
        r".venv\Scripts\pip install -r requirements.txt")

    db = root / "knowledge/laws/laws.sqlite"
    acts = yaml.safe_load((root / "agents/legal/sources.yaml").read_text("utf-8"))["acts"]
    if not db.exists():
        add(False, "база законов", r".venv\Scripts\python.exe -X utf8 scripts\load_lexuz.py")
    else:
        con = sqlite3.connect(db)
        have = {(c, l) for c, l in con.execute("SELECT DISTINCT code, language FROM fragments")}
        need = [(a["code"], lang) for a in acts for lang in a["act_id"]]
        lack = sorted({c for c, l in need if (c, l) not in have})
        add(not lack, f"база законов: {len({c for c, _ in have})} актов" + (f", нет: {', '.join(lack)}" if lack else ""),
            "загрузить недостающие: " + " ; ".join(rf".venv\Scripts\python.exe -X utf8 scripts\load_lexuz.py --code {c}" for c in lack))

    env = read_dotenv(root / ".env")
    add((root / ".env").exists(), ".env " + ("есть" if (root / ".env").exists() else "нет"), "создать из .env.example (docs/TELEGRAM.md, шаг 3)")
    add(bool(env.get("TELEGRAM_BOT_TOKEN")), "токен бота " + ("задан" if env.get("TELEGRAM_BOT_TOKEN") else "не задан"),
        r'"ТОКЕН" | .venv\Scripts\python.exe -X utf8 scripts\env_set.py TELEGRAM_BOT_TOKEN')
    names = [n for n in (env.get("TELEGRAM_ALLOWED_USERNAMES") or "").split(",") if n.strip()]
    paired = parse_paired(env.get("TELEGRAM_ALLOWED_IDS") or "")
    owner = (env.get("TELEGRAM_OWNER_ID") or "").strip().isdigit()
    add(bool(names or paired or owner), f"разрешённые аккаунты: имён {len(names)}, привязано {len(paired)}",
        "вписать TELEGRAM_ALLOWED_USERNAMES (docs/TELEGRAM.md, шаг 3)")
    if names and len(paired) < len(names):
        add(False, "привязка аккаунтов", "с каждого разрешённого аккаунта отправить боту /start")

    cli = (env.get("CLAUDE_CLI") or env.get("CLAUDE_BIN") or "claude").strip()
    found = shutil.which(cli) or (Path(cli).exists() and cli)
    add(bool(found), "Claude Code CLI " + ("найден" if found else f"не найден ({cli})"),
        "установить Claude Code (code.claude.com) или вписать полный путь к claude.exe в CLAUDE_CLI в .env")

    tg = yaml.safe_load((root / "config/telegram.yaml").read_text("utf-8")) or {}
    add(bool(tg.get("enabled")), "Telegram включён в config/telegram.yaml", "поставить enabled: true")
    add((root / ".claude/settings.auto.json").exists(), "узкие права для фоновых запусков (.claude/settings.auto.json)",
        "файл должен быть в репозитории: git pull")
    add(not (root / "PAUSE").exists(), "аварийная пауза выключена", "удалить файл PAUSE или /resume в боте")
    return out


def main() -> int:
    res = check()
    for ok, what, fix in res:
        print(("[ок]   " if ok else "[надо] ") + what + ("" if ok or not fix else f"\n         → {fix}"))
    bad = sum(not ok for ok, _, _ in res)
    print("\nВсё готово: запускайте бота (docs/TELEGRAM.md, шаг 4)." if not bad else f"\nОсталось пунктов: {bad}.")
    return 0 if not bad else 1


if __name__ == "__main__":
    raise SystemExit(main())
