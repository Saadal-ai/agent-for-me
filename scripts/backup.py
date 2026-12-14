"""Резервная копия рабочей папки (OPERATIONS.md, раздел 13; docs/BACKUP.md).

  .venv\\Scripts\\python.exe -X utf8 scripts\\backup.py            # копия во все пункты из config/backup.yaml
  .venv\\Scripts\\python.exe -X utf8 scripts\\backup.py --force    # даже при PAUSE и свежей копии
  .venv\\Scripts\\python.exe -X utf8 scripts\\backup.py --list     # какие копии есть
  .venv\\Scripts\\python.exe -X utf8 scripts\\backup.py --verify backups\\backup-....zip
  .venv\\Scripts\\python.exe -X utf8 scripts\\backup.py --restore backups\\backup-....zip   # в restore\\<имя>\\
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.core.backup import BackupConfig, dest_path, restore, run_backup, verify_archive, NAME_GLOB  # noqa: E402


def log_action(text: str) -> None:
    log = ROOT / "logs" / "actions.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a", encoding="utf-8") as f:
        f.write(f"{datetime.now().isoformat(timespec='seconds')} backup: {text}\n")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--verify")
    ap.add_argument("--restore")
    a = ap.parse_args()
    cfg = BackupConfig.load(ROOT / "config" / "backup.yaml")
    if a.list:
        for d in cfg.destinations:
            ddir = dest_path(ROOT, d)
            items = sorted(ddir.glob(NAME_GLOB)) if ddir.exists() else []
            print(f"{d.name} ({ddir}): {len(items)} из {d.keep}")
            for p in items:
                print(f"  {p.name}  {p.stat().st_size / 1e6:.1f} МБ")
        return 0
    if a.verify:
        problem = verify_archive(Path(a.verify))
        print(problem or "архив цел, совпадает с manifest.json")
        return 1 if problem else 0
    if a.restore:
        out = restore(ROOT, Path(a.restore))
        print(f"Распаковано в {out.relative_to(ROOT)}. Живые файлы не тронуты: нужное перенесите сами.")
        log_action(f"restore {Path(a.restore).name} -> {out.relative_to(ROOT)}")
        return 0
    try:
        lines = run_backup(ROOT, cfg, force=a.force)
    except Exception as e:  # noqa: BLE001
        print(f"Ошибка: {e}")
        log_action(f"ошибка: {e}")
        return 1
    for line in lines:
        print(line)
        log_action(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
