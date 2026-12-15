"""Консольный режим юридического агента: python -X utf8 -m src.cli <команда>

  search "меня остановили и хотят досмотреть"   поиск норм (язык определяется сам)
  article KoAP 289 [--lang uz]                 текст статьи
  check outbox/ответ.md [--lang ru]            детерминированная проверка ссылок и цитат
  brv 15.09.2026 [кратность]                   БРВ на дату и сумма штрафа
  research-apply work/research/<файл>.json     кандидаты в источники и запросы владельцу (из субагента research)
Ответ по смыслу пишет сессия Claude Code по .claude/skills/legal-answer.
"""
from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

from .core.knowledge import store
from .core.knowledge.normalize import detect_language
from .core.retrieval.search import search
from .core.tools import brv
from .core.verifier.citations import check_answer


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="src.cli")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search"); s.add_argument("query"); s.add_argument("--lang"); s.add_argument("-k", type=int, default=8)
    a = sub.add_parser("article"); a.add_argument("code"); a.add_argument("article"); a.add_argument("--lang", default="ru")
    c = sub.add_parser("check"); c.add_argument("file"); c.add_argument("--lang", default="ru")
    b = sub.add_parser("brv"); b.add_argument("date"); b.add_argument("multiple", nargs="?", type=float)
    cd = sub.add_parser("cards"); cd.add_argument("task_id")
    rs = sub.add_parser("research-apply"); rs.add_argument("file")
    args = ap.parse_args(argv)

    if args.cmd == "research-apply":
        from .core.research import apply_file
        from .core.review_queue import ReviewQueue
        p = Path(args.file).resolve()
        if Path("work/research").resolve() not in p.parents:
            print("файл должен лежать в work/research/"); return 1
        res = apply_file(Path("."), p, ReviewQueue(Path(".")))
        for e in res["errors"]:
            print("  ошибка схемы:", e)
        for cid, status, url in res["sources"]:
            print(f"  источник {cid}: {status} ({url})")
        for topic, why in res["requests"]:
            print(f"  запрос «{topic}»: {why}")
        return 1 if res["errors"] else 0

    if args.cmd == "cards":
        import re as _re
        from .core.cards import process
        if not _re.fullmatch(r"[0-9A-Za-z-]{1,40}", args.task_id):
            print("недопустимый id задачи"); return 1
        res = process(Path("."), args.task_id)
        print(f"Книга {res['book_id']}: принято карточек {res['accepted']}, отклонено {len(res['rejected'])}, "
              f"подозрений на внедрённые инструкции {res['injections']}. Карточки ждут одобрения (/review).")
        for r in res["rejected"][:20]:
            print("  отклонено:", r)
        return 0

    if args.cmd == "brv":
        d, m, y = args.date.split(".")
        day = date(int(y), int(m), int(d))
        if args.multiple is None:
            v = brv.brv_on(day)
            total = None
        else:
            total, v = brv.fine_in_sum(args.multiple, day)
        flag = "" if v.verified else "  [?] НЕ ПРОВЕРЕНО по официальному акту"
        value = f"{v.value:,}".replace(",", " ")
        print(f"БРВ на {args.date}: {value} сум (с {v.valid_from:%d.%m.%Y}; {v.basis}){flag}")
        if total is not None:
            print(f"Штраф {args.multiple:g} БРВ = {total:,} сум".replace(",", " "))
        return 0

    con = store.connect()
    if args.cmd == "search":
        lang = args.lang or detect_language(args.query)
        for r in search(con, args.query, language=lang, k=args.k):
            mark = " (неофиц. перевод)" if r["unofficial_translation"] else ""
            unit = "п." if r["code"] == "PDD" else "ст."
            print(f"[{r['code']} {unit} {r['article']} ч. {r['part']}]{mark} {r['article_title']}\n    {r['text'][:300]}\n")
        return 0
    if args.cmd == "article":
        rows = store.get_part(con, args.code, args.article, language=args.lang)
        if not rows:
            print("Нет в базе."); return 1
        unit = "п." if args.code == "PDD" else "ст."
        print(f"{args.code} {unit} {args.article}. {rows[0]['article_title']}  ({rows[0]['source_url']}, загружено {rows[0]['fetched_at']})")
        for r in rows:
            mark = " [неофиц. перевод]" if r["unofficial_translation"] else ""
            print(f"  ч. {r['part']}{mark}: {r['text']}")
        return 0
    if args.cmd == "check":
        res = check_answer(con, Path(args.file).read_text("utf-8"), quote_language=args.lang)
        print(f"Ссылок: {len(res.citations)}, найдено в базе: {sum(c['found'] for c in res.citations)}")
        for w in dict.fromkeys(res.warnings): print("  ⚠", w)
        for e in res.errors: print("  ✗", e)
        print("ПРОЙДЕНО" if res.ok else "НЕ ПРОЙДЕНО")
        return 0 if res.ok else 2
    return 1


if __name__ == "__main__":
    sys.exit(main())
