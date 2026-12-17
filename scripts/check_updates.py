"""Еженедельная проверка lex.uz: изменился ли текст актов в базе (без модели).

  python -X utf8 scripts/check_updates.py                 # все акты из sources.yaml, отчёт в reports/updates/
  python -X utf8 scripts/check_updates.py --code NK
  python -X utf8 scripts/check_updates.py --apply         # изменившиеся акты сразу перезагрузить в базу
  python -X utf8 scripts/check_updates.py --notify        # отчёт коротко в Telegram владельцу (токен из .env)
  Из Telegram: /laws запускает ту же проверку (без --apply), /laws last показывает итог последней.

Страницы скачиваются в data/raw/lexuz/check/ (пауза между запросами как у загрузчика), разбираются тем же
кодом, что и загрузка, и сравниваются с базой по тексту частей. Смотрит также новые даты будущих редакций
и записи knowledge/reference/pending_changes.yaml: если цитата изменения уже есть в тексте lex.uz, запись
можно удалять после перезагрузки акта. Текст страниц это данные: из них ничего не выполняется.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import yaml  # noqa: E402

from load_lexuz import RAW, export_markdown, load_pages  # noqa: E402
from src.core.knowledge import store  # noqa: E402
from src.core.knowledge.normalize import normalize  # noqa: E402

CHECK_DIR = RAW / "check"
REPORTS = ROOT / "reports/updates"
RETRY_PAUSE_S = 15


def diff_act(con, code: str, lang: str, frags) -> dict:
    """Сравнение новых фрагментов с базой по статьям: изменённые, новые, исчезнувшие."""
    old: dict[str, list[str]] = {}
    for art, text in con.execute("SELECT article, text FROM fragments WHERE code=? AND language=? ORDER BY article, part",
                                 (code, lang)):
        old.setdefault(art, []).append(text)
    new: dict[str, list[str]] = {}
    for f in frags:
        new.setdefault(f.article, []).append(f.text)
    changed = sorted((a for a in old.keys() & new.keys() if old[a] != new[a]), key=_art_key)
    added = sorted(new.keys() - old.keys(), key=_art_key)
    removed = sorted(old.keys() - new.keys(), key=_art_key)
    return {"changed": changed, "added": added, "removed": removed, "was_empty": not old}


def _art_key(a: str):
    head = a.split("^")[0]
    return (0, int(head), a) if head.isdigit() else (1, 0, a)


def pending_status(pending: list[dict], texts: dict[tuple[str, str], str]) -> list[str]:
    """Записи pending_changes.yaml, чья цитата уже есть в свежем тексте lex.uz."""
    out = []
    for entry in pending:
        if "uz" in (entry.get("incorporated_in") or []):
            continue  # узбекский уже с изменением; ждём русский перевод (сверка вручную, цитаты ru нет)
        for ch in entry.get("changes", []):
            q = ch.get("quote_uz")
            body = texts.get((entry["act"], "uz"))
            if q and body and normalize(q, "uz") in body:
                out.append(f"{entry['act']} ст. {ch['article']}: изменение «{entry['law'][:40]}…» уже внесено на lex.uz; "
                           f"перезагрузить {entry['act']} и удалить запись из pending_changes.yaml")
    return out


def run(codes: set[str] | None, *, from_raw: bool, apply: bool, raw_dir: Path = CHECK_DIR,
        root: Path = ROOT) -> tuple[str, dict]:
    cfg = yaml.safe_load((root / "agents/legal/sources.yaml").read_text("utf-8"))
    con = store.connect(root / store.DEFAULT_DB)
    lines, summary = [f"# Проверка lex.uz {date.today():%d.%m.%Y}", ""], {"changed": [], "errors": [], "future": []}
    texts: dict[tuple[str, str], str] = {}
    for act in cfg["acts"]:
        if codes and act["code"] not in codes:
            continue
        for lang, urls in act["urls"].items():
            name = f"{act['code']}_{lang}"
            try:
                try:
                    frags, meta, page = load_pages(act, lang, urls, from_raw=from_raw, raw_dir=raw_dir)
                except OSError:  # обрыв связи: один повтор через паузу
                    time.sleep(RETRY_PAUSE_S)
                    frags, meta, page = load_pages(act, lang, urls, from_raw=from_raw, raw_dir=raw_dir)
            except (Exception, SystemExit) as e:  # noqa: BLE001 — один акт не должен останавливать проверку
                summary["errors"].append(name)
                lines.append(f"- {name}: ОШИБКА загрузки или разбора: {str(e)[:200]}")
                continue
            texts[(act["code"], lang)] = normalize(" ".join(f.text for f in frags), lang)
            d = diff_act(con, act["code"], lang, frags)
            row = con.execute("SELECT future_changes FROM acts WHERE code=? AND language=?", (act["code"], lang)).fetchone()
            old_fut = set(filter(None, (row[0] if row else "").split(",")))
            new_fut = set(filter(None, meta["future_changes"].split(",")))
            if new_fut - old_fut:
                summary["future"].append(f"{name}: {', '.join(sorted(new_fut - old_fut))}")
            if d["was_empty"]:
                lines.append(f"- {name}: в базе нет, загрузите: scripts/load_lexuz.py --code {act['code']}")
                summary["changed"].append(name)
            elif d["changed"] or d["added"] or d["removed"]:
                summary["changed"].append(name)
                part = []
                for key, title in (("changed", "изменены"), ("added", "новые"), ("removed", "исчезли")):
                    if d[key]:
                        part.append(f"{title}: {', '.join(d[key][:30])}" + (" …" if len(d[key]) > 30 else ""))
                lines.append(f"- {name}: " + "; ".join(part))
                if apply:
                    store.replace_act(con, act["code"], lang, [f.to_dict() for f in frags], meta)
                    export_markdown(act["code"], lang, frags, act.get("structure", "articles"))
                    lines.append(f"  перезагружено в базу ({len(frags)} частей)")
            else:
                lines.append(f"- {name}: без изменений")
    pend_path = root / "knowledge/reference/pending_changes.yaml"
    pend = yaml.safe_load(pend_path.read_text("utf-8")) if pend_path.exists() else []
    done = pending_status(pend or [], texts)
    if summary["future"]:
        lines += ["", "## Новые будущие редакции (проверить, что меняется и с какой даты)"] + [f"- {x}" for x in summary["future"]]
    if done:
        lines += ["", "## Ожидаемые изменения уже внесены"] + [f"- {x}" for x in done]
    summary["pending_done"] = done
    if summary["changed"] and not apply:
        lines += ["", "Перезагрузить изменившиеся: `python -X utf8 scripts/check_updates.py --apply` "
                      "(или scripts/load_lexuz.py --code КОД), затем прогнать тесты и эталоны."]
    return "\n".join(lines) + "\n", summary


def short_text(summary: dict) -> str:
    if not (summary["changed"] or summary["errors"] or summary["future"] or summary["pending_done"]):
        return "Проверка lex.uz: изменений в законах базы нет."
    parts = ["Проверка lex.uz:"]
    if summary["changed"]:
        parts.append("изменились " + ", ".join(summary["changed"]))
    if summary["future"]:
        parts.append("новые будущие редакции: " + "; ".join(summary["future"]))
    if summary["pending_done"]:
        parts.append(f"внесено ожидаемых изменений: {len(summary['pending_done'])}")
    if summary["errors"]:
        parts.append("не удалось проверить: " + ", ".join(summary["errors"]))
    return "\n".join(parts) + "\nПодробно: reports/updates/"


def save_report(report: str, summary: dict, reports: Path = REPORTS) -> Path:
    """Отчёт в reports/updates/ДАТА.md и итог в last.json (его читает /laws last в Telegram)."""
    reports.mkdir(parents=True, exist_ok=True)
    out = reports / f"{date.today():%Y-%m-%d}.md"
    out.write_text(report, "utf-8")
    (reports / "last.json").write_text(json.dumps(dict(summary, date=date.today().isoformat()),
                                                  ensure_ascii=False, indent=1), "utf-8")
    return out


def last_text(reports: Path = REPORTS) -> str:
    """Итог последней проверки коротко (без сети)."""
    path = reports / "last.json"
    if not path.exists():
        return "Проверок lex.uz ещё не было. Запустите /laws."
    summary = json.loads(path.read_text("utf-8"))
    for key in ("changed", "errors", "future", "pending_done"):
        summary.setdefault(key, [])
    when = summary.get("date") or date.fromtimestamp(path.stat().st_mtime).isoformat()
    return f"Последняя проверка {date.fromisoformat(when):%d.%m.%Y}.\n" + short_text(summary)


def check_and_save(codes: set[str] | None = None, *, root: Path = ROOT, reports: Path = REPORTS) -> str:
    """Проверка без --apply для Telegram (/laws): база не меняется, итог коротким текстом."""
    report, summary = run(codes, from_raw=False, apply=False, root=root)
    save_report(report, summary, reports)
    text = short_text(summary)
    if summary["changed"]:
        text += "\nПерезагрузка в базу только на компьютере: scripts/check_updates.py --apply, затем тесты."
    return text


def notify(text: str, root: Path = ROOT) -> int:
    """Короткий отчёт владельцу в Telegram (Bot API, только привязанным аккаунтам). Токен не печатается."""
    from src.transport.telegram_logic import Secrets, read_dotenv
    try:
        sec = Secrets.from_env(read_dotenv(root / ".env"))
    except ValueError as e:
        print(f"Telegram: {e}")
        return 0
    sent = 0
    for chat in sorted(sec.allowed_ids):
        data = urllib.parse.urlencode({"chat_id": chat, "text": text}).encode()
        try:
            urllib.request.urlopen(f"https://api.telegram.org/bot{sec.token}/sendMessage", data=data, timeout=30).read()
            sent += 1
        except Exception as e:  # noqa: BLE001
            print(f"Telegram: не отправлено ({type(e).__name__})")
    return sent


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--code", action="append")
    ap.add_argument("--from-raw", action="store_true", help="без сети: из data/raw/lexuz/check/")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--notify", action="store_true")
    a = ap.parse_args()
    report, summary = run(set(a.code) if a.code else None, from_raw=a.from_raw, apply=a.apply)
    save_report(report, summary)
    print(report)
    if a.notify:
        notify(short_text(summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
