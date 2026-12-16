"""Загрузка и нарезка актов с lex.uz в базу знаний.

  python -X utf8 scripts/load_lexuz.py            # все акты из agents/legal/sources.yaml (раздел acts)
  python -X utf8 scripts/load_lexuz.py --code KoAP
  python -X utf8 scripts/load_lexuz.py --from-raw  # без сети: из уже скачанных data/raw/lexuz/
Файлы, скачанные владельцем вручную, кладутся в data/raw/manual/<code>_<lang>.html и берутся с --from-raw.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import yaml  # noqa: E402

from src.core.acquisition.lexuz_fetch import fetch  # noqa: E402
from src.core.acquisition.lexuz_parse import parse_act, future_change_dates  # noqa: E402
from src.core.knowledge import store  # noqa: E402

RAW = ROOT / "data/raw/lexuz"
MANUAL = ROOT / "data/raw/manual"


def export_markdown(code: str, lang: str, frags, structure: str = "articles") -> None:
    """Статьи в виде markdown-файлов: их читает субагент verifier (у него нет командной строки)."""
    out = ROOT / "knowledge/laws/export" / f"{code}_{lang}"
    out.mkdir(parents=True, exist_ok=True)
    by_art: dict[str, list] = {}
    for f in frags:
        by_art.setdefault(f.article, []).append(f)
    for art, parts in by_art.items():
        unit = "п." if structure == "std_points" or (structure == "points" and art[:1].isdigit()) else ("" if structure == "points" else ("сч." if structure == "accounts" else "ст."))
        lines = [f"# {code} {unit} {art}. {parts[0].article_title}".replace("  ", " "), f"Источник: {parts[0].source_url} · загружено {parts[0].fetched_at}", ""]
        for f in parts:
            mark = " [неофициальный перевод]" if f.unofficial_translation else ""
            lines.append(f"ч. {f.part}{mark}: {f.text}")
        (out / f"{art.replace('^', '_')}.md").write_text("\n".join(lines) + "\n", "utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--code")
    ap.add_argument("--from-raw", action="store_true")
    a = ap.parse_args()
    cfg = yaml.safe_load((ROOT / "agents/legal/sources.yaml").read_text("utf-8"))
    con = store.connect(ROOT / store.DEFAULT_DB)
    for act in cfg["acts"]:
        if a.code and act["code"] != a.code:
            continue
        for lang, url in act["urls"].items():
            name = f"{act['code']}_{lang}"
            manual = MANUAL / f"{name}.html"
            if manual.exists():
                path, meta = manual, {"url": url, "fetched_at": "manual", "sha256": ""}
            elif a.from_raw:
                path = RAW / f"{name}.html"
                meta = json.loads((RAW / f"{name}.meta.json").read_text("utf-8"))
            else:
                path, meta = fetch(url, RAW, name)
            page = path.read_text("utf-8")
            frags = parse_act(page, code=act["code"], act_id=act["act_id"][lang], language=lang,
                              source_url=url, fetched_at=meta["fetched_at"],
                              edition_date=meta["fetched_at"][:10], min_articles=act.get("min_articles", 1),
                              structure=act.get("structure", "articles"), appendix=act.get("appendix", 1))
            if act.get("embedded_edition"):
                # Закон «о внесении изменений», утверждающий новую редакцию: сначала идут статьи самого
                # закона-обёртки (поручения, вступление в силу), потом новая редакция с её статьи 1.
                start = next(i for i, f in enumerate(frags) if f.article == "1")
                frags = frags[start:]
            meta.update(act_id=act["act_id"][lang], title=act["title"], source_url=url,
                        future_changes=",".join(future_change_dates(page)))
            n = store.replace_act(con, act["code"], lang, [f.to_dict() for f in frags], meta)
            arts = len({f.article for f in frags})
            fut = meta["future_changes"] or "нет"
            structure = act.get("structure", "articles")
            export_markdown(act["code"], lang, frags, structure)
            if structure == "points":
                pts = len({f.article for f in frags if f.article[:1].isdigit()})
                other = len({f.article for f in frags}) - pts
                print(f"{name}: {pts} пунктов Правил, ещё {other} блоков (пункты постановления, приложения), "
                      f"{n} частей; будущие редакции: {fut}")
            else:
                print(f"{name}: {arts} статей, {n} частей; будущие редакции: {fut}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
