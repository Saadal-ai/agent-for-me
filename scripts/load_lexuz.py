"""Загрузка и нарезка актов с lex.uz в базу знаний.

  python -X utf8 scripts/load_lexuz.py            # все акты из agents/legal/sources.yaml (раздел acts)
  python -X utf8 scripts/load_lexuz.py --code KoAP
  python -X utf8 scripts/load_lexuz.py --from-raw  # без сети: из уже скачанных data/raw/lexuz/
  python -X utf8 scripts/load_lexuz.py --missing   # только акты и языки, которых нет в базе (новое облако, свежий клон)
Файлы, скачанные владельцем вручную, кладутся в data/raw/manual/<code>_<lang>.html и берутся с --from-raw.
"""
from __future__ import annotations

import argparse
import json
import re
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


REPEALED_RE = re.compile(r"(?:Акт утратил силу|Ҳужжат кучини йўқотган|Hujjat kuchini yo.qotgan)(?:&nbsp;|\s)*[\d.]*")


def load_pages(act: dict, lang: str, urls, *, from_raw: bool = False, raw_dir: Path = RAW):
    """Скачать (или взять из raw_dir) и разобрать все страницы акта на одном языке.
    Возвращает (фрагменты, meta первой страницы, склеенный html)."""
    # Кодекс из нескольких частей на разных страницах (ГК: часть первая и вторая): список адресов,
    # части склеиваются в один код, нумерация статей у них сквозная.
    urls = urls if isinstance(urls, list) else [urls]
    ids = act["act_id"][lang]
    ids = ids if isinstance(ids, list) else [ids]
    frags, pages, metas = [], [], []
    for k, (url, act_id) in enumerate(zip(urls, ids)):
        name = f"{act['code']}_{lang}" + (f"_{k + 1}" if k else "")
        manual = MANUAL / f"{name}.html"
        if manual.exists():
            path, meta = manual, {"url": url, "fetched_at": "manual", "sha256": ""}
        elif from_raw:
            path = raw_dir / f"{name}.html"
            meta = json.loads((raw_dir / f"{name}.meta.json").read_text("utf-8"))
        else:
            path, meta = fetch(url, raw_dir, name)
        page = path.read_text("utf-8")
        m = REPEALED_RE.search(page)
        if m:
            # 22.12.2026: ПКМ № 845 (прописка) был загружен как действующий, хотя утратил силу 06.05.2026
            raise ValueError(f"{name}: акт утратил силу ({re.sub(r'<[^>]+>|&nbsp;', ' ', m.group(0)).strip()}); "
                             "найдите новый акт и замените адрес в sources.yaml")
        if lang == "ru" and "Текст акта приводится на узбекском языке" in page:
            raise ValueError(f"{name}: русского текста нет (lex.uz: «Текст акта приводится на узбекском языке»); "
                             "оставьте в sources.yaml только uz")
        part = parse_act(page, code=act["code"], act_id=act_id, language=lang,
                         source_url=url, fetched_at=meta["fetched_at"],
                         edition_date=meta["fetched_at"][:10],
                         min_articles=act.get("min_articles", 1) if len(urls) == 1 else 1,
                         structure=act.get("structure", "articles"), appendix=act.get("appendix", 1),
                         appendix_table=act.get("appendix_table", False))
        if act.get("embedded_edition"):
            # Закон «о внесении изменений», утверждающий новую редакцию: сначала идут статьи самого
            # закона-обёртки (поручения, вступление в силу), потом новая редакция с её статьи 1.
            # У обёртки бывают свои «Статья 1–3» (ЗРУ-580 к Закону «О банках»): берём последнее начало статьи 1.
            start = [i for i, f in enumerate(part) if f.article == "1" and f.part == 1][-1]
            part = part[start:]
        frags += part
        pages.append(page)
        metas.append(meta)
    if len({f.article for f in frags}) < act.get("min_articles", 1):
        raise SystemExit(f"{act['code']}_{lang}: статей меньше min_articles")
    dup = len({(f.article, f.part) for f in frags}) != len(frags)
    if dup:
        raise SystemExit(f"{act['code']}_{lang}: статьи частей кодекса пересекаются")
    meta, url, page = metas[0], urls[0], "".join(pages)
    meta.update(act_id=",".join(ids), title=act["title"], source_url=" ".join(urls),
                future_changes=",".join(future_change_dates(page)))
    return frags, meta, page


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--code")
    ap.add_argument("--from-raw", action="store_true")
    ap.add_argument("--missing", action="store_true", help="пропустить акты и языки, которые уже есть в базе")
    a = ap.parse_args()
    cfg = yaml.safe_load((ROOT / "agents/legal/sources.yaml").read_text("utf-8"))
    con = store.connect(ROOT / store.DEFAULT_DB)
    have = store.loaded_acts(con) if a.missing else set()
    todo = [(act, lang) for act in cfg["acts"] if not a.code or act["code"] == a.code
            for lang in act["urls"] if (act["code"], lang) not in have]
    if a.missing:
        print(f"нет в базе: {len(todo)} (акт, язык)" + (": " + ", ".join(f"{x['code']}_{l}" for x, l in todo) if todo else ""))
    for act, lang in todo:
        urls = act["urls"][lang]
        frags, meta, page = load_pages(act, lang, urls, from_raw=a.from_raw)
        name = f"{act['code']}_{lang}"
        url = meta["source_url"]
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
