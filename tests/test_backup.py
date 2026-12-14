"""Резервные копии без сети: .env не попадает, ротация, проверка, PAUSE, свежая копия, восстановление."""
import sqlite3
import zipfile
from datetime import datetime, timedelta

import pytest

from src.core.backup import BackupConfig, Destination, collect, restore, run_backup, verify_archive

SECRET_NAME = "." + "env"


@pytest.fixture()
def root(tmp_path):
    for d in ("knowledge/laws", "learning/cases", "config", "locks", "logs"):
        (tmp_path / d).mkdir(parents=True)
    (tmp_path / "knowledge" / "a.md").write_text("знание", "utf-8")
    (tmp_path / "learning" / "cases" / "c.md").write_text("случай", "utf-8")
    (tmp_path / "config" / "mode.yaml").write_text("mode: claude_code_only\n", "utf-8")
    (tmp_path / "config" / SECRET_NAME).write_text("SECRET=1\n", "utf-8")
    (tmp_path / "knowledge" / "x.tmp").write_text("tmp", "utf-8")
    db = sqlite3.connect(tmp_path / "knowledge" / "laws" / "laws.sqlite")
    db.execute("create table t(x)")
    db.execute("insert into t values (42)")
    db.commit()
    db.close()
    return tmp_path


def cfg(keep=3, interval=0, extra=()):
    return BackupConfig([Destination("local", "backups/", keep), *extra],
                        ["knowledge/", "learning/", "config/", "backups/", "../outside"], [], interval)


def test_collect_excludes_secrets_tmp_and_backups(root):
    (root / "backups").mkdir()
    (root / "backups" / "old.zip").write_text("x", "utf-8")
    rels = {p.relative_to(root).as_posix() for p in collect(root, cfg(), skip_dirs=[root / "backups"])}
    assert rels == {"knowledge/a.md", "learning/cases/c.md", "config/mode.yaml", "knowledge/laws/laws.sqlite"}


def test_backup_verify_rotate(root):
    t0 = datetime(2026, 12, 14, 10, 0, 0)
    for i in range(5):
        lines = run_backup(root, cfg(keep=3), now=t0 + timedelta(hours=i))
        assert "проверка пройдена" in lines[0]
    archives = sorted((root / "backups").glob("backup-*.zip"))
    assert [a.name for a in archives] == [f"backup-20261214-{h:02d}0000.zip" for h in (12, 13, 14)]
    assert verify_archive(archives[-1]) is None
    with zipfile.ZipFile(archives[-1]) as z:
        names = set(z.namelist())
    assert "config/" + SECRET_NAME not in names
    assert "manifest.json" in names and "knowledge/laws/laws.sqlite" in names
    assert not (root / "locks" / "backup.lock").exists()


def test_tampered_archive_detected(root):
    run_backup(root, cfg(), now=datetime(2026, 12, 14, 10))
    a = next((root / "backups").glob("backup-*.zip"))
    with zipfile.ZipFile(a, "a") as z:
        z.writestr("knowledge/evil.md", "x")
    assert "не совпадает" in verify_archive(a)


def test_pause_interval_and_missing_destination(root):
    (root / "PAUSE").write_text("x", "utf-8")
    assert "пауза" in run_backup(root, cfg())[0]
    (root / "PAUSE").unlink()
    t0 = datetime(2026, 12, 14, 10)
    usb = Destination("usb", str(root / "no_such_drive"), 5)
    c = cfg(interval=20, extra=[usb])
    lines = run_backup(root, c, now=t0)
    assert "проверка пройдена" in lines[0] and "недоступна" in lines[1]
    assert "свежая копия" in run_backup(root, c, now=t0 + timedelta(hours=3))[0]
    assert "проверка пройдена" in run_backup(root, c, now=t0 + timedelta(hours=21))[0]


def test_restore_to_new_folder(root):
    run_backup(root, cfg(), now=datetime(2026, 12, 14, 10))
    a = next((root / "backups").glob("backup-*.zip"))
    out = restore(root, a)
    assert out == root / "restore" / a.stem
    assert (out / "knowledge" / "a.md").read_text("utf-8") == "знание"
    db = sqlite3.connect(out / "knowledge" / "laws" / "laws.sqlite")
    assert db.execute("select x from t").fetchone() == (42,)
    db.close()
    with pytest.raises(RuntimeError):
        restore(root, a)  # повторно в ту же папку нельзя


def test_project_config():
    from pathlib import Path
    c = BackupConfig.load(Path(__file__).resolve().parents[1] / "config" / "backup.yaml")
    assert c.destinations and c.destinations[0].keep >= 7
    assert "knowledge/" in c.include and "learning/" in c.include and "config/" in c.include
