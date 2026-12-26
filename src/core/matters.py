"""Дела владельца: хронология, документы, сроки и задачи по одному спору или сделке (26.12.2026).

Хранится только на компьютере владельца: work/matters/<имя>/matter.json (папка в .gitignore, в резервную копию
входит). Личные данные людей вырезает anonymize до записи; стороны называются по ролям. Удаления нет: дело
закрывают, запись отмечают выполненной.
"""
from __future__ import annotations

import json
import os
import re
from datetime import date, datetime
from pathlib import Path

from .anonymize import anonymize

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "work" / "matters"
KINDS = {"event": "Событие", "doc": "Документ", "deadline": "Срок", "todo": "Задача"}
SLUG_RE = re.compile(r"[a-z0-9][a-z0-9-]{1,40}")
MAX_TEXT = 600
SOON_DAYS = 7


class MatterError(ValueError):
    """Понятная владельцу ошибка: печатается как есть."""


def _path(slug: str, base: Path) -> Path:
    if not SLUG_RE.fullmatch(slug):
        raise MatterError("имя дела: латинские буквы, цифры и дефис, от 2 до 41 знака (например dolg-2026)")
    return base / slug / "matter.json"


def _clean(text: str) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    if not text:
        raise MatterError("пустой текст")
    if len(text) > MAX_TEXT:
        raise MatterError(f"текст длиннее {MAX_TEXT} знаков: запишите коротко, сам документ храните отдельно")
    return anonymize(text).text


def _day(value: str | None) -> str | None:
    if not value:
        return None
    for fmt in ("%Y-%m-%d", "%d.%m.%Y"):
        try:
            return datetime.strptime(value, fmt).date().isoformat()
        except ValueError:
            pass
    raise MatterError(f"дата «{value}»: нужен вид ДД.ММ.ГГГГ")


def _save(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), "utf-8")
    os.replace(tmp, path)


def load(slug: str, base: Path = BASE) -> dict:
    path = _path(slug, base)
    if not path.exists():
        raise MatterError(f"дела «{slug}» нет: список печатает matter list")
    return json.loads(path.read_text("utf-8"))


def create(slug: str, title: str, *, today: date | None = None, base: Path = BASE) -> dict:
    path = _path(slug, base)
    if path.exists():
        raise MatterError(f"дело «{slug}» уже есть")
    data = {"slug": slug, "title": _clean(title), "status": "open",
            "created": (today or date.today()).isoformat(), "items": []}
    _save(path, data)
    return data


def add(slug: str, kind: str, text: str, *, day: str | None = None, source: str | None = None,
        base: Path = BASE) -> dict:
    if kind not in KINDS:
        raise MatterError(f"вид записи: {', '.join(KINDS)}")
    data = load(slug, base)
    if data["status"] != "open":
        raise MatterError(f"дело «{slug}» закрыто")
    iso = _day(day)
    if kind == "deadline" and not iso:
        raise MatterError("у срока должна быть дата (--date)")
    item = {"n": len(data["items"]) + 1, "kind": kind, "date": iso, "text": _clean(text),
            "source": _clean(source) if source else None, "done": False}
    data["items"].append(item)
    _save(_path(slug, base), data)
    return item


def done(slug: str, n: int, *, base: Path = BASE) -> dict:
    data = load(slug, base)
    item = next((i for i in data["items"] if i["n"] == n), None)
    if item is None:
        raise MatterError(f"записи {n} в деле нет")
    if item["kind"] not in ("deadline", "todo"):
        raise MatterError("выполненными отмечают только сроки и задачи")
    item["done"] = True
    _save(_path(slug, base), data)
    return item


def close(slug: str, *, today: date | None = None, base: Path = BASE) -> dict:
    data = load(slug, base)
    data["status"] = "closed"
    data["closed"] = (today or date.today()).isoformat()
    _save(_path(slug, base), data)
    return data


def list_all(base: Path = BASE) -> list[dict]:
    found = [json.loads(p.read_text("utf-8")) for p in sorted(base.glob("*/matter.json"))]
    return sorted(found, key=lambda d: d["status"] != "open")


def _ru(iso: str | None) -> str:
    return date.fromisoformat(iso).strftime("%d.%m.%Y") if iso else "без даты"


def _mark(item: dict, today: date) -> str:
    if item["done"]:
        return "✓ "
    if item["kind"] != "deadline":
        return ""
    left = (date.fromisoformat(item["date"]) - today).days
    if left < 0:
        return f"‼ просрочено на {-left} дн.: "
    return f"⚠ осталось {left} дн.: " if left <= SOON_DAYS else f"осталось {left} дн.: "


def _line(item: dict, today: date) -> str:
    src = f" (источник: {item['source']})" if item["source"] else ""
    return f"  {item['n']}. {_ru(item['date'])} {_mark(item, today)}{item['text']}{src}"


def render(data: dict, *, today: date | None = None) -> str:
    """Дело целиком: сначала сроки и задачи, затем хронология и документы. Порядок по дате, без даты в конце."""
    today = today or date.today()
    out = [f"{data['title']} ({data['slug']}, {'открыто' if data['status'] == 'open' else 'закрыто'})"]
    order = lambda i: (i["date"] is None, i["date"] or "", i["n"])  # noqa: E731
    for kind, name in (("deadline", "Сроки"), ("todo", "Задачи"), ("event", "Хронология"), ("doc", "Документы")):
        rows = sorted((i for i in data["items"] if i["kind"] == kind), key=lambda i: (i["done"], *order(i)))
        out.append(f"{name}:" if rows else f"{name}: нет записей")
        out += [_line(i, today) for i in rows]
    return "\n".join(out)


def summary(data: dict, *, today: date | None = None) -> str:
    today = today or date.today()
    dates = sorted(i["date"] for i in data["items"] if i["kind"] == "deadline" and not i["done"])
    if data["status"] != "open":
        tail = "закрыто"
    elif not dates:
        tail = "открытых сроков нет"
    else:
        late = sum(date.fromisoformat(d) < today for d in dates)
        tail = f"ближайший срок {_ru(dates[0])}" + (f", просрочено: {late}" if late else "")
    return f"{data['slug']}: {data['title']} ({tail})"


def run(args) -> int:
    """Команды `src.cli matter …`."""
    try:
        if args.what == "list":
            rows = list_all()
            print("\n".join(summary(d) for d in rows) if rows else "Дел пока нет.")
        elif args.what == "new":
            print("Создано:", summary(create(args.slug, args.title)))
        elif args.what == "show":
            print(render(load(args.slug)))
        elif args.what == "add":
            item = add(args.slug, args.kind, args.text, day=args.date, source=args.source)
            print("Записано:", _line(item, date.today()).strip())
        elif args.what == "done":
            print("Выполнено:", done(args.slug, args.n)["text"])
        elif args.what == "close":
            print("Закрыто:", close(args.slug)["title"])
    except MatterError as e:
        print("Ошибка:", e)
        return 2
    return 0
