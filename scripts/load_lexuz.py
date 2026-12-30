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
RAW_FUTURE = ROOT / "data/raw/lexuz_future"
RAW_PAST = ROOT / "data/raw/lexuz_past"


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


# 30.12.2026: закон об обращениях был загружен со страницы, где текст остановился на 2017 году: lex.uz ставит
# предупреждение, а новая редакция лежит внутри закона, который её утвердил (embedded_edition).
REPLACED_RE = re.compile(r"class=\"act_warning\"[^>]*>\s*(?:Акт изложен в новой редакции|Ҳужжат янги таҳрирда қабул қилинган|Hujjat yangi tahrirda qabul qilingan)")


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
        if REPLACED_RE.search(page):
            raise ValueError(f"{name}: на странице прежняя редакция (lex.uz: «Акт изложен в новой редакции»); "
                             "возьмите закон, утвердивший новую редакцию, и поставьте embedded_edition: true")
        if lang == "ru" and "Текст акта приводится на узбекском языке" in page:
            raise ValueError(f"{name}: русского текста нет (lex.uz: «Текст акта приводится на узбекском языке»); "
                             "оставьте в sources.yaml только uz")
        part = parse_act(page, code=act["code"], act_id=act_id, language=lang,
                         source_url=url, fetched_at=meta["fetched_at"],
                         edition_date=meta["fetched_at"][:10],
                         min_articles=act.get("min_articles", 1) if len(urls) == 1 else 1,
                         structure=act.get("structure", "articles"), appendix=_appendix(act, lang),
                         appendix_table=act.get("appendix_table", False),
                         appendix_only=act.get("appendix_only"))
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
    # 23.12.2026: на странице ПКМ № 592 пункты 76 и 127 повторены дословно (ошибка вёрстки lex.uz):
    # точные повторы (та же статья, часть и текст) отбрасываем, разные тексты под одним номером по-прежнему ошибка.
    seen_exact, uniq = set(), []
    for f in frags:
        key = (f.article, f.part, f.text)
        if key not in seen_exact:
            seen_exact.add(key)
            uniq.append(f)
    frags = uniq
    dup = len({(f.article, f.part) for f in frags}) != len(frags)
    if dup:
        raise SystemExit(f"{act['code']}_{lang}: статьи частей кодекса пересекаются")
    meta, url, page = metas[0], urls[0], "".join(pages)
    meta.update(act_id=",".join(ids), title=act["title"], source_url=" ".join(urls),
                future_changes=",".join(future_change_dates(page)))
    return frags, meta, page


def _appendix(act: dict, lang: str) -> int:
    """Номер приложения на странице; словарь {ru: 2, uz: 3}, если страницы на двух языках устроены по-разному."""
    value = act.get("appendix", 1)
    return value[lang] if isinstance(value, dict) else value


def _ondate(url: str, date: str) -> str:
    return url.split("?")[0] + f"?ONDATE={date}"


def load_future(con, act: dict, lang: str, frags, dates: list[str], *, from_raw: bool = False) -> None:
    """Принятые, но ещё не вступившие редакции (lex.uz: ссылки «изменения, вступающие в силу с …»).
    В базу идут только статьи, которые в будущей редакции отличаются от действующей (23.12.2026)."""
    urls = act["urls"][lang]
    urls = urls if isinstance(urls, list) else [urls]
    current = [f.to_dict() for f in frags]
    for date in dates:
        raw_dir = RAW_FUTURE / (date[6:10] + date[3:5] + date[:2])
        if from_raw and not (raw_dir / f"{act['code']}_{lang}.html").exists():
            continue
        try:
            if not from_raw:
                # Кодекс из нескольких страниц (ГК): будущая редакция бывает только у одной из них,
                # для остальных lex.uz на ONDATE отвечает 404, и берётся действующая страница.
                for k, u in enumerate(urls):
                    name = f"{act['code']}_{lang}" + (f"_{k + 1}" if k else "")
                    cur_page = RAW / f"{name}.html"
                    if len(urls) > 1 and cur_page.exists() and f"ONDATE={date}" not in cur_page.read_text("utf-8"):
                        raw_dir.mkdir(parents=True, exist_ok=True)
                        (raw_dir / f"{name}.html").write_bytes(cur_page.read_bytes())
                        (raw_dir / f"{name}.meta.json").write_bytes((RAW / f"{name}.meta.json").read_bytes())
                    else:
                        fetch(_ondate(u, date), raw_dir, name)
            ffrags, fmeta, _ = load_pages(act, lang, [_ondate(u, date) for u in urls], from_raw=True,
                                          raw_dir=raw_dir)
        except (ValueError, SystemExit, Exception) as e:  # будущая редакция не должна ломать загрузку
            print(f"  {act['code']}_{lang} ред. {date}: не загружена ({str(e)[:160]})")
            continue
        rows = store.future_diff(current, [f.to_dict() for f in ffrags])
        store.replace_future(con, act["code"], lang, date, rows, _ondate(urls[0], date), fmeta["fetched_at"])
        kinds = {k: len({r["article"] for r in rows if r["kind"] == k}) for k in ("changed", "new", "repealed")}
        print(f"  {act['code']}_{lang} ред. с {date}: изменено статей {kinds['changed']}, новых {kinds['new']}, "
              f"исключено {kinds['repealed']}")


def load_past(con, act: dict, lang: str, *, from_raw: bool = False, have: dict | None = None) -> None:
    """Прежние редакции (past_editions в sources.yaml): только названные статьи, в отдельную таблицу.
    lex.uz открывает прежнюю редакцию лишь по точной дате её начала и со временем: ?ONDATE=01.01.2023%2000."""
    cfg = act.get("past_editions") or {}
    name = f"{act['code']}_{lang}"
    for date in cfg.get("dates", []):
        if have is not None and set(cfg["articles"]) <= have.get((act["code"], lang, date), set()):
            continue
        raw_dir = RAW_PAST / (date[6:10] + date[3:5] + date[:2])
        if from_raw and not (raw_dir / f"{name}.html").exists():
            continue
        url = act["urls"][lang] + f"?ONDATE={date}%2000"
        try:
            if from_raw:
                path = raw_dir / f"{name}.html"
                meta = json.loads((raw_dir / f"{name}.meta.json").read_text("utf-8"))
            else:
                path, meta = fetch(url, raw_dir, name)
            frags = parse_act(path.read_text("utf-8"), code=act["code"], act_id=act["act_id"][lang], language=lang,
                              source_url=url, fetched_at=meta["fetched_at"], edition_date=date,
                              min_articles=act.get("min_articles", 1) - 50, structure=act.get("structure", "articles"),
                              appendix=1, appendix_table=False, appendix_only=None)
        except (Exception, SystemExit) as e:  # прежняя редакция не должна ломать загрузку действующих
            print(f"  {name} на {date}: не загружена ({str(e)[:160]})")
            continue
        frags = [f for f in frags if f.article in cfg["articles"]]
        gone = sorted(set(cfg["articles"]) - {f.article for f in frags})
        n = len(frags)  # часть 0 отмечает статью, которой в этой редакции нет: --missing её больше не ищет
        store.replace_past(con, act["code"], lang, date, [f.to_dict() for f in frags]
                           + [dict(article=x, part=0, text="") for x in gone], url, meta["fetched_at"])
        export_markdown(f"{act['code']}_red_{date}", lang, frags)
        print(f"  {name} на {date}: {n} частей прежней редакции" + (f"; нет статей {', '.join(gone)}" if gone else ""))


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
        if meta["future_changes"]:
            load_future(con, act, lang, frags, meta["future_changes"].split(","), from_raw=a.from_raw)
    # Будущие редакции актов, загруженных раньше (до 23.12.2026 их текст не сохранялся)
    done = {(x["code"], l) for x, l in todo}
    have_future = store.future_loaded(con)
    for act in cfg["acts"]:
        if a.code and act["code"] != a.code:
            continue
        for lang in act["urls"]:
            if (act["code"], lang) in done:
                continue
            row = con.execute("SELECT future_changes FROM acts WHERE code=? AND language=? ORDER BY fetched_at DESC",
                              (act["code"], lang)).fetchone()
            dates = [d for d in ((row[0] if row else "") or "").split(",")
                     if d and (act["code"], lang, d) not in have_future]
            if not dates:
                continue
            frags = [_Frag(dict(r)) for r in con.execute(
                "SELECT * FROM fragments WHERE code=? AND language=? ORDER BY id", (act["code"], lang))]
            load_future(con, act, lang, frags, dates, from_raw=a.from_raw)
    past = store.past_loaded(con) if a.missing else None
    for act in cfg["acts"]:
        if act.get("past_editions") and (not a.code or act["code"] == a.code):
            for lang in act["urls"]:
                load_past(con, act, lang, from_raw=a.from_raw, have=past)
    from src.core.knowledge.xref import build as build_xrefs
    print(f"связи между актами: {build_xrefs(con)}")
    from src.core.retrieval import semantic
    if semantic.available():  # 26.12.2026: векторы для поиска по смыслу, только для новых фрагментов
        import subprocess
        subprocess.run([sys.executable, "-X", "utf8", str(Path(__file__).with_name("build_embeddings.py"))], check=False)  # 23.12.2026: блок «Ссылаются на эту норму» в article
    return 0


class _Frag:
    """Строка базы с тем же интерфейсом, что у Fragment (to_dict), для сравнения с будущей редакцией."""
    def __init__(self, d: dict):
        self.d = d

    def to_dict(self) -> dict:
        return self.d


if __name__ == "__main__":
    raise SystemExit(main())
