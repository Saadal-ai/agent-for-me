"""Резервные копии (OPERATIONS.md, раздел 13): zip-архивы папок из config/backup.yaml в каждый пункт назначения.

- .env и другие исключения (config: exclude) в архив не попадают никогда;
- базы SQLite копируются через sqlite3 backup API (целостная копия, даже если база открыта);
- в архиве manifest.json: список файлов, размеры, sha256; после записи архив проверяется;
- ротация: в каждом пункте назначения хранится keep последних архивов (удаляются только свои backup-*.zip);
- блокировка locks/backup.lock от двойного запуска; файл PAUSE останавливает (кроме --force);
- min_interval_hours: если свежая копия уже есть, новая не создаётся (планировщик может запускать часто).
Восстановление только в новую папку restore/<имя>/, живые файлы не перезаписываются.
"""
from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import sqlite3
import tempfile
import time
import zipfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import yaml

NAME_FMT = "backup-%Y%m%d-%H%M%S.zip"
NAME_GLOB = "backup-????????-??????.zip"
ALWAYS_EXCLUDE = [".env", ".env.*.tmp", "*.tmp", "__pycache__", "*.pyc", "PAUSE"]
LOCK_STALE_S = 2 * 3600


@dataclass
class Destination:
    name: str
    path: str
    keep: int = 7


@dataclass
class BackupConfig:
    destinations: list[Destination]
    include: list[str]
    exclude: list[str] = field(default_factory=list)
    min_interval_hours: float = 0

    @classmethod
    def load(cls, path: Path) -> "BackupConfig":
        data = yaml.safe_load(path.read_text("utf-8")) or {}
        dests = [Destination(**d) for d in data.get("destinations", [])]
        return cls(dests, list(data.get("include", [])), list(data.get("exclude", [])),
                   float(data.get("min_interval_hours", 0)))


def _excluded(rel: str, patterns: list[str]) -> bool:
    parts = rel.split("/")
    for pat in patterns:
        pat = pat.rstrip("/")
        if fnmatch.fnmatch(rel, pat) or any(fnmatch.fnmatch(p, pat) for p in parts):
            return True
    return False


def collect(root: Path, cfg: BackupConfig, skip_dirs: list[Path] = ()) -> list[Path]:
    """Файлы для архива (без исключений и без самих папок с копиями)."""
    patterns = ALWAYS_EXCLUDE + cfg.exclude
    skip = [d.resolve() for d in skip_dirs]
    out: list[Path] = []
    for inc in cfg.include:
        base = (root / inc).resolve()
        if not base.exists() or root.resolve() not in (base, *base.parents):
            continue  # только внутри рабочей папки
        items = [base] if base.is_file() else sorted(base.rglob("*"))
        for p in items:
            if not p.is_file():
                continue
            rp = p.resolve()
            if any(s == rp or s in rp.parents for s in skip):
                continue
            rel = rp.relative_to(root.resolve()).as_posix()
            if _excluded(rel, patterns):
                continue
            out.append(p)
    return sorted(set(out))


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _sqlite_copy(src: Path, tmpdir: Path) -> Path:
    dst = tmpdir / (src.name + ".copy")
    s = sqlite3.connect(f"file:{src.as_posix()}?mode=ro", uri=True)
    d = sqlite3.connect(dst)
    try:
        s.backup(d)
    finally:
        d.close()
        s.close()
    return dst


def make_archive(root: Path, files: list[Path], target: Path) -> dict:
    """Пишет архив во временный файл, проверяет и только потом переименовывает в target."""
    manifest = {"created": datetime.now().isoformat(timespec="seconds"), "files": {}}
    tmp_zip = target.with_name(target.name + ".tmp")
    with tempfile.TemporaryDirectory(dir=root / "locks") as td:
        tdir = Path(td)
        with zipfile.ZipFile(tmp_zip, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            for p in files:
                rel = p.resolve().relative_to(root.resolve()).as_posix()
                src = _sqlite_copy(p, tdir) if p.suffix in (".sqlite", ".db") else p
                z.write(src, rel)
                manifest["files"][rel] = {"size": src.stat().st_size, "sha256": _sha256(src)}
            z.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=1))
    problem = verify_archive(tmp_zip)
    if problem:
        tmp_zip.unlink(missing_ok=True)
        raise RuntimeError(f"архив не прошёл проверку: {problem}")
    os.replace(tmp_zip, target)
    return manifest


def verify_archive(path: Path) -> str | None:
    """None, если архив цел и совпадает с manifest.json; иначе описание проблемы."""
    try:
        with zipfile.ZipFile(path) as z:
            bad = z.testzip()
            if bad:
                return f"повреждён файл {bad}"
            man = json.loads(z.read("manifest.json"))
            names = set(z.namelist()) - {"manifest.json"}
            if names != set(man["files"]):
                return "список файлов не совпадает с manifest.json"
            for rel, meta in man["files"].items():
                if hashlib.sha256(z.read(rel)).hexdigest() != meta["sha256"]:
                    return f"sha256 не совпадает: {rel}"
            if any(_excluded(n, [".env"]) for n in names):
                return "в архиве .env"
    except (zipfile.BadZipFile, KeyError, json.JSONDecodeError, OSError) as e:
        return f"{e.__class__.__name__}: {e}"
    return None


def rotate(dest_dir: Path, keep: int) -> list[Path]:
    archives = sorted(dest_dir.glob(NAME_GLOB))
    old = archives[:-keep] if keep > 0 else []
    for p in old:
        p.unlink()
    return old


def latest(dest_dir: Path) -> Path | None:
    archives = sorted(dest_dir.glob(NAME_GLOB))
    return archives[-1] if archives else None


def dest_path(root: Path, d: Destination) -> Path:
    p = Path(d.path)
    return p if p.is_absolute() else root / p


class Lock:
    def __init__(self, path: Path):
        self.path = path

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.exists() and time.time() - self.path.stat().st_mtime < LOCK_STALE_S:
            raise RuntimeError("уже идёт другое резервное копирование (locks/backup.lock)")
        self.path.write_text(str(os.getpid()), "utf-8")
        return self

    def __exit__(self, *exc):
        self.path.unlink(missing_ok=True)


def run_backup(root: Path, cfg: BackupConfig, *, force: bool = False, now: datetime | None = None) -> list[str]:
    """Одна копия в каждый доступный пункт назначения. Возвращает строки отчёта."""
    report: list[str] = []
    if (root / "PAUSE").exists() and not force:
        return ["пауза (файл PAUSE): копия не создана"]
    now = now or datetime.now()
    dest_dirs = [dest_path(root, d) for d in cfg.destinations]
    with Lock(root / "locks" / "backup.lock"):
        files = collect(root, cfg, skip_dirs=dest_dirs)
        for d, ddir in zip(cfg.destinations, dest_dirs):
            if not ddir.exists():
                if d.path.rstrip("/\\") and not Path(d.path).is_absolute():
                    ddir.mkdir(parents=True, exist_ok=True)
                else:
                    report.append(f"{d.name}: папка {ddir} недоступна (диск не подключён?), пропуск")
                    continue
            last = latest(ddir)
            if last and not force and cfg.min_interval_hours:
                age_h = (now - datetime.strptime(last.name, NAME_FMT)).total_seconds() / 3600
                if age_h < cfg.min_interval_hours:
                    report.append(f"{d.name}: свежая копия {last.name} ({age_h:.1f} ч), новая не нужна")
                    continue
            target = ddir / now.strftime(NAME_FMT)
            man = make_archive(root, files, target)
            removed = rotate(ddir, d.keep)
            size_mb = target.stat().st_size / 1e6
            report.append(f"{d.name}: {target.name}, файлов {len(man['files'])}, {size_mb:.1f} МБ, "
                          f"проверка пройдена; удалено старых: {len(removed)}")
    return report


def restore(root: Path, archive: Path) -> Path:
    """Распаковывает архив в restore/<имя архива>/ (новая папка). Живые файлы не трогает."""
    problem = verify_archive(archive)
    if problem:
        raise RuntimeError(f"архив повреждён: {problem}")
    out = root / "restore" / archive.stem
    if out.exists():
        raise RuntimeError(f"{out} уже есть: удалите или переименуйте её сами")
    out.mkdir(parents=True)
    with zipfile.ZipFile(archive) as z:
        for n in z.namelist():
            dst = (out / n).resolve()
            if out.resolve() not in dst.parents:
                raise RuntimeError(f"подозрительный путь в архиве: {n}")
        z.extractall(out)
    return out
