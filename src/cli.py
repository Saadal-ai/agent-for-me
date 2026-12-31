"""Консольный режим юридического агента: python -X utf8 -m src.cli <команда>

  search "меня остановили и хотят досмотреть"   поиск норм (язык определяется сам)
  article KoAP 289 [--lang uz]                 текст статьи
  check outbox/ответ.md [--lang ru]            детерминированная проверка ссылок и цитат
  brv 15.09.2026 [кратность]                   БРВ на дату и сумма штрафа
  ref [слово]                                  справочные факты (телефоны, куда обращаться) с источником и статусом
  codes [слово или код]                        какой акт по теме, его код и вид ссылки (agents/legal/CODES.md)
  calc ndfl|ndfl-exempt|ndfl-benefit|property|penya|turnover|vat|vat-from-gross|profit|social|legal-property|legal-land|land|depreciation|inventory|payroll|alimony|unregistered ...  налоги кодом (финансовый агент)
  research-apply work/research/<файл>.json     кандидаты в источники и запросы владельцу (из субагента research)
Ответ по смыслу пишет сессия Claude Code по .claude/skills/legal-answer.
"""
from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

from .core.knowledge import criminal_norms, store
from .core.knowledge.normalize import detect_language
from .core.retrieval.search import search
from .core.tools import brv
from .core.verifier.citations import check_answer


def _criminal_lines(koap_article: str, query: str | None = None) -> list[str]:
    """Уголовные статьи рядом со статьёй КоАП: бот называет их вместе со штрафом и условием."""
    return [f"    рядом УК ст. {n.uk} ч. {n.part}" + (f" (к ч. {', '.join(map(str, sorted(n.parts)))})" if n.parts else "")
            + f": {n.condition}" for n in criminal_norms.for_article(koap_article, text=query)]


def _passed(date: str) -> bool:
    import datetime as _dt
    return _dt.date(int(date[6:]), int(date[3:5]), int(date[:2])) <= _dt.date.today()


def _multiple(text: str) -> float:
    """Кратность БРВ: «3», «0,1» или дробь «1/3», как в КоАП («от одной третьей до одной»)."""
    from fractions import Fraction
    try:
        return float(Fraction(text.replace(",", ".")))
    except (ValueError, ZeroDivisionError):
        raise argparse.ArgumentTypeError(f"не понимаю кратность «{text}»: нужно число или дробь вида 1/3")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="src.cli")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search"); s.add_argument("query"); s.add_argument("--lang"); s.add_argument("-k", type=int, default=20)
    a = sub.add_parser("article"); a.add_argument("code"); a.add_argument("article"); a.add_argument("--lang", default="ru")
    fu = sub.add_parser("future", help="статьи принятых, но ещё не вступивших редакций акта")
    fu.add_argument("code"); fu.add_argument("--lang", default="ru"); fu.add_argument("--grep", default="")
    pa = sub.add_parser("past", help="прежние редакции статей (ставки за прошлые годы)")
    pa.add_argument("code"); pa.add_argument("article", nargs="?"); pa.add_argument("date", nargs="?")
    pa.add_argument("--lang", default="ru")
    tc = sub.add_parser("toc"); tc.add_argument("code"); tc.add_argument("--lang", default="ru")
    tc.add_argument("--grep", default=None, help="регулярное выражение по заголовку или главе")
    c = sub.add_parser("check"); c.add_argument("file"); c.add_argument("--lang", default=None)
    c.add_argument("--full", default=None, help="полный ответ, если file это версия для Telegram (.tg.md)")
    b = sub.add_parser("brv"); b.add_argument("date"); b.add_argument("multiple", nargs="?", type=_multiple)
    cd = sub.add_parser("cards"); cd.add_argument("task_id")
    dp = sub.add_parser("doc-points"); dp.add_argument("task_id")
    rs = sub.add_parser("research-apply"); rs.add_argument("file")
    rf = sub.add_parser("ref"); rf.add_argument("query", nargs="?", default="")
    tp = sub.add_parser("topics", help="бытовые темы и их главные нормы; с номером темы печатает тексты норм")
    tp.add_argument("number", nargs="*", type=int); tp.add_argument("--lang", default="ru", choices=["ru", "uz"])
    co = sub.add_parser("codes", help="какой акт по теме и как на него ссылаться"); co.add_argument("query", nargs="*")
    mt = sub.add_parser("matter", help="дела владельца: хронология, документы, сроки"); ms = mt.add_subparsers(dest="what", required=True)
    ms.add_parser("list")
    m1 = ms.add_parser("new"); m1.add_argument("slug"); m1.add_argument("title")
    m2 = ms.add_parser("add"); m2.add_argument("slug"); m2.add_argument("kind", choices=["event", "doc", "deadline", "todo"])
    m2.add_argument("text"); m2.add_argument("--date", default=None); m2.add_argument("--source", default=None)
    m3 = ms.add_parser("done"); m3.add_argument("slug"); m3.add_argument("n", type=int)
    for name in ("show", "close"):
        ms.add_parser(name).add_argument("slug")
    cl = sub.add_parser("calc"); cs = cl.add_subparsers(dest="what", required=True)
    c1 = cs.add_parser("ndfl"); c1.add_argument("income", type=int); c1.add_argument("--kind", default="general",
                                                                                     choices=["general", "dividends_interest"])
    c2 = cs.add_parser("property"); c2.add_argument("value", type=int); c2.add_argument("area", type=float)
    c2.add_argument("--village", action="store_true"); c2.add_argument("--business", action="store_true")
    c2.add_argument("--months", type=int, default=12); c2.add_argument("--coef", type=float, default=1.0)
    c3 = cs.add_parser("penya"); c3.add_argument("unpaid", type=int); c3.add_argument("due"); c3.add_argument("paid")
    c11 = cs.add_parser("ndfl-exempt"); c11.add_argument("kind"); c11.add_argument("amount", type=int)
    c11.add_argument("--date", default=None)
    c12 = cs.add_parser("ndfl-benefit"); c12.add_argument("monthly_income", type=int); c12.add_argument("--months", type=int, default=12)
    c12.add_argument("--group", default="general", choices=["general", "disabled"]); c12.add_argument("--date", default=None)
    c14 = cs.add_parser("depreciation"); c14.add_argument("cost", type=int); c14.add_argument("life_years", type=int)
    c14.add_argument("--method", default="straight", choices=["straight", "production", "double_declining", "sum_of_years"])
    c14.add_argument("--salvage", type=int, default=0); c14.add_argument("--year", type=int, default=1)
    c14.add_argument("--units-total", type=float, default=None); c14.add_argument("--units-year", type=float, default=None)
    c15 = cs.add_parser("inventory"); c15.add_argument("issued", type=float)
    c15.add_argument("--lot", action="append", required=True, help="КОЛИЧЕСТВО:ЦЕНА, первая партия = остаток на начало")
    c15.add_argument("--method", default="fifo", choices=["fifo", "aveco"])
    c16 = cs.add_parser("payroll"); c16.add_argument("gross", type=int)
    c16.add_argument("--category", default="general", choices=["general", "budget"])
    c17 = cs.add_parser("alimony"); c17.add_argument("monthly_income", type=int); c17.add_argument("children", type=int)
    c17.add_argument("--date", default=None)
    c13 = cs.add_parser("legal-land"); c13.add_argument("area", type=float); c13.add_argument("region")
    c13.add_argument("--coef", type=float, default=1.0); c13.add_argument("--months", type=int, default=12)
    c13.add_argument("--unfinished", action="store_true"); c13.add_argument("--no-docs", action="store_true")
    c13.add_argument("--turnover-payer", action="store_true"); c13.add_argument("--individual-business", action="store_true")
    c10 = cs.add_parser("land"); c10.add_argument("area", type=float); c10.add_argument("region")
    c10.add_argument("--coef", type=float, default=1.0); c10.add_argument("--months", type=int, default=12)
    c10.add_argument("--triple", action="store_true")
    c4 = cs.add_parser("turnover"); c4.add_argument("turnover", type=int)
    c4.add_argument("--category", default="general",
                    choices=["general", "retail_city", "retail_other", "retail_remote", "ip_selfemployed"])
    c4.add_argument("--year-income", type=int)
    c18 = cs.add_parser("unregistered", help="работа без регистрации: налог, пеня, штрафы, уголовный порог")
    c18.add_argument("income", type=int); c18.add_argument("start"); c18.add_argument("--date", default=None)
    c18.add_argument("--costs", type=int, default=0)
    c18.add_argument("--kind", default="general", choices=["general", "retail_city", "retail_other", "retail_remote"],
                     help="ставка 2023–2025 годов: услуги и производство или розница по месту торговли")
    c18.add_argument("--place", default=None, choices=["tashkent", "center", "city", "other"],
                     help="твёрдая сумма 2023–2025 годов: Ташкент, областной центр или Нукус, другой город, другой населённый пункт")
    c5 = cs.add_parser("vat"); c5.add_argument("sales_base", type=int); c5.add_argument("--input-vat", type=int, default=0)
    c6 = cs.add_parser("vat-from-gross"); c6.add_argument("gross", type=int)
    c7 = cs.add_parser("profit"); c7.add_argument("profit", type=int)
    c7.add_argument("--category", default="general", choices=["general", "bank", "mobile_polyethylene", "dividends", "markets"])
    c8 = cs.add_parser("social"); c8.add_argument("payroll", type=int)
    c8.add_argument("--category", default="general", choices=["general", "budget"])
    c9 = cs.add_parser("legal-property"); c9.add_argument("value", type=int); c9.add_argument("--area", type=float, default=0)
    c9.add_argument("--location", default="tashkent", choices=["tashkent", "center", "other"])
    c9.add_argument("--kind", default="general", choices=["general", "unfinished", "infrastructure"])
    c9.add_argument("--turnover-payer", action="store_true"); c9.add_argument("--min-coef", type=float, default=1.0)
    for c in (c2, c4, c7, c9, c10, c13):
        c.add_argument("--year", type=int, default=None, choices=range(2026, 2036), metavar="ГГГГ", help="за какой год налог (по умолчанию текущий); ставки 2026 и 2027 разные")
    args = ap.parse_args(argv)

    if args.cmd == "ref":
        from .core.tools import practical
        facts = practical.find(args.query)
        print("\n".join(practical.format_fact(f) for f in facts) if facts else
              "В справочнике нет такого факта: в ответе не называйте, пометьте [?].")
        return 0
    if args.cmd == "topics":
        from .core.knowledge import topic_norms
        if not args.number:
            print(topic_norms.listing())
            return 0
        topics = topic_norms.load()
        if any(not 1 <= n <= len(topics) for n in args.number):
            print(f"Темы нумеруются от 1 до {len(topics)}: src.cli topics"); return 1
        con = store.connect()
        for n in args.number:
            print(f"{n}. {topics[n - 1].what}")
            for code, article, part in topics[n - 1].norms:
                lang = "uz" if code in topic_norms.UZ_ONLY else args.lang
                for r in store.get_part(con, code, article, part, language=lang):
                    print(f"[{code} {'п.' if code == 'PDD' else 'ст.'} {article} ч. {part}{', uz' if lang == 'uz' else ''}] "
                          f"{r['article_title']}\n    {r['text']}")
            print("Это главные нормы темы, не все: открой статьи целиком (article) и продолжай поиск.\n")
        return 0
    if args.cmd == "codes":
        from .core.knowledge import codes
        query = " ".join(args.query)
        if not query:
            print(codes.index())
            return 0
        acts = codes.find(query)
        print("\n".join(a.line() for a in acts[:8]) if acts else
              "По этим словам акта в справочнике нет. Полный список тем: src.cli codes")
        return 0
    if args.cmd == "matter":
        from .core import matters
        return matters.run(args)
    if args.cmd == "calc":
        from .core.tools import business_tax as bt
        from .core.tools import personal_tax as pt
        def _d(x):  # ДД.ММ.ГГГГ или ГГГГ-ММ-ДД
            if "-" in x:
                return date.fromisoformat(x)
            d, m, y = x.split(".")
            return date(int(y), int(m), int(d))
        if args.what == "unregistered":
            from .core.tools.unregistered import unregistered
            try:
                print("\n".join(unregistered(args.income, _d(args.start), _d(args.date) if args.date else date.today(),
                                             costs=args.costs, kind=args.kind,
                                             place=args.place).lines))
            except ValueError as e:
                print(f"Не посчитано: {e}"); return 1
            return 0
        if args.what == "ndfl":
            res = pt.ndfl(args.income, kind=args.kind)
        elif args.what == "ndfl-exempt":
            res = pt.ndfl_exempt(args.kind, args.amount, _d(args.date) if args.date else date.today())
        elif args.what == "ndfl-benefit":
            res = pt.ndfl_benefit(args.monthly_income, args.months, _d(args.date) if args.date else date.today(),
                                  group=args.group)
        elif args.what == "depreciation":
            from .core.tools import accounting as acc
            res = acc.depreciation(args.cost, args.life_years, method=args.method, salvage=args.salvage, year=args.year,
                                   units_total=args.units_total, units_year=args.units_year)
        elif args.what == "inventory":
            from .core.tools import accounting as acc
            lots = [(float(x.split(":")[0]), int(x.split(":")[1])) for x in args.lot]
            res = acc.inventory_cost(lots, args.issued, method=args.method)
        elif args.what == "payroll":
            res = bt.payroll(args.gross, category=args.category)
        elif args.what == "alimony":
            from .core.tools import family
            res = family.child_support(args.monthly_income, args.children, _d(args.date) if args.date else date.today())
        elif args.what == "legal-land":
            res = bt.legal_land_tax(args.area, args.region, coefficient=args.coef, months=args.months,
                                    unfinished=args.unfinished, no_docs=args.no_docs, turnover_payer=args.turnover_payer,
                                    individual_business=args.individual_business, year=args.year)
        elif args.what == "property":
            res = pt.property_tax(args.value, args.area, in_city=not args.village, business=args.business,
                                  months=args.months, coefficient=args.coef, year=args.year)
        elif args.what == "penya":
            res = pt.penya(args.unpaid, _d(args.due), _d(args.paid))
        elif args.what == "land":
            res = pt.land_tax(args.area, args.region, coefficient=args.coef, months=args.months, triple=args.triple, year=args.year)
        elif args.what == "turnover":
            res = bt.turnover_tax(args.turnover, category=args.category, year_income=args.year_income, year=args.year)
        elif args.what == "vat":
            res = bt.vat(args.sales_base, args.input_vat)
        elif args.what == "vat-from-gross":
            res = bt.vat_from_gross(args.gross)
        elif args.what == "profit":
            res = bt.profit_tax(args.profit, category=args.category, year=args.year)
        elif args.what == "legal-property":
            res = bt.legal_property_tax(args.value, args.area, location=args.location, kind=args.kind,
                                        turnover_payer=args.turnover_payer, min_coef=args.min_coef, year=args.year)
        else:
            res = bt.social_tax(args.payroll, category=args.category)
        sp = lambda n: f"{n:,}".replace(",", " ")
        print(f"Итого: {sp(res.amount)} сум ({res.formula})")
        for when, x in res.schedule:
            print(f"  {when}: {sp(x)} сум")
        print("Нормы: " + ", ".join(res.cites))
        for w in res.warnings:
            print("  " + w)
        return 0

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

    if args.cmd == "doc-points":
        import re as _re
        from .core.doc_points import process as doc_process
        if not _re.fullmatch(r"[0-9A-Za-z-]{1,40}", args.task_id):
            print("недопустимый id задачи"); return 1
        try:
            res = doc_process(Path("."), args.task_id)
        except (FileNotFoundError, ValueError) as e:
            print(e); return 1
        print(f"Пунктов {len(res['points'])}, отклонено {len(res['rejected'])}, непрочитанных кусков "
              f"{len(res['unread'])}. Итог: work/docs/{args.task_id}/points.json")
        for r in res["rejected"][:20]:
            print("  отклонено:", r)
        for u in res["unread"]:
            print(f"  не прочитан кусок {u['chunk']} (стр. {u['pages'][0]}–{u['pages'][1]}): {u['why']}")
        return 0

    if args.cmd == "brv":
        day = brv._parse_date(args.date)
        if args.multiple is None:
            v = brv.brv_on(day)
            total = None
        else:
            total, v = brv.fine_in_sum(args.multiple, day)
        flag = "" if v.verified else "  [?] НЕ ПРОВЕРЕНО по официальному акту"
        value = f"{v.value:,}".replace(",", " ")
        print(f"БРВ на {args.date}: {value} сум (с {v.valid_from:%d.%m.%Y}; {v.basis}){flag}")
        if total is not None:
            print(f"Штраф {args.multiple:.4g} БРВ = {total:,} сум".replace(",", " "))
        return 0

    con = store.connect()
    if getattr(args, "code", None) and args.cmd in ("article", "toc", "future", "past"):
        # Код акта можно дать и как в ссылке ответа (ЗОП, ЖилК, ГК): агенты путали `article ZOP 7` и PROK (23.12.2026)
        import re as _re2
        from .core.verifier.citations import CODE_ALIASES
        codes = {r[0] for r in con.execute("SELECT DISTINCT code FROM acts")}
        if args.code not in codes:
            alias = CODE_ALIASES.get(_re2.sub(r"\s+", "", args.code.lower()))
            if alias:
                args.code = alias
    if args.cmd in ("search", "article", "toc", "check") and not store.loaded_acts(con):
        # Свежий клон или новое облако: файл базы не хранится в git. Пустая база дала бы «ничего не найдено»
        # и ответ без норм, поэтому падаем громко и говорим, что сделать.
        print("ОШИБКА: база законов пуста (knowledge/laws/laws.sqlite не в git). "
              "Загрузите акты: python -X utf8 scripts/load_lexuz.py --missing", file=sys.stderr)
        return 3
    if args.cmd == "search":
        lang = args.lang or detect_language(args.query)
        from .core.knowledge import topic_norms
        from .core.knowledge.ru_lag import ru_lag
        if menu := topic_norms.menu(args.query):
            print(menu + "\n")
        for r in search(con, args.query, language=lang, k=args.k):
            mark = " (неофиц. перевод)" if r["unofficial_translation"] else ""
            if r["language"] == "ru" and ru_lag(con, r["code"], r["article"]):
                mark += " (русский текст, возможно, отстал: см. article)"
            fut = sorted({x["effective_from"] for x in store.get_future(con, r["code"], r["article"], language=lang)})
            now, later = [d for d in fut if _passed(d)], [d for d in fut if not _passed(d)]
            if now:
                mark += f" (ТЕКСТ УСТАРЕЛ, уже действует редакция с {', '.join(now)}: см. article)"
            if later:
                mark += f" (принята новая редакция с {', '.join(later)}: см. article)"
            scan = sorted({x["effective_from"] for x in store.scan_editions(r["code"], r["article"])}, key=lambda d: d[6:] + d[3:5])
            if lang == "ru" and scan:
                mark += f" (статья изменена с {', '.join(scan)}, текст только узбекский: article {r['code']} {r['article']} --lang uz)"
            unit = "п." if r["code"] == "PDD" else "ст."
            print(f"[{r['code']} {unit} {r['article']} ч. {r['part']}]{mark} {r['article_title']}\n    {r['text'][:300]}")
            for line in _criminal_lines(r["article"], args.query) if r["code"] == "KoAP" else []:
                print(line)
            print()
        return 0
    if args.cmd == "toc":
        # Оглавление кодекса: статья, заголовок, глава. Когда поиск по словам не нашёл подходящей нормы,
        # агент выбирает статью по смыслу заголовка (поиск не понимает бытовых слов, модель понимает).
        import re as _re
        rx = _re.compile(args.grep.replace("\\|", "|"), _re.I) if args.grep else None  # «а\\|б» как в grep
        seen, last_ch = set(), None
        q = ("SELECT article, article_title, chapter, text FROM fragments WHERE code=? AND language=? ORDER BY id")
        lang = args.lang
        if not con.execute("SELECT 1 FROM fragments WHERE code=? AND language=? LIMIT 1", (args.code, lang)).fetchone():
            lang = "uz"  # акт есть только на узбекском (например, НСБУ 21)
            print("(текст только на узбекском, официальный)")
        for art, title, ch, text in con.execute(q, (args.code, lang)):
            if art in seen:
                continue
            seen.add(art)
            if not title or title == ch:  # у пунктов заголовка нет: показываем начало текста, иначе выбирать не по чему
                words = _re.sub(rf"^{_re.escape(str(art))}\s*\.\s*", "", text)
                title = words if len(words) <= 110 else words[:110].rsplit(" ", 1)[0] + "…"
            if rx and not (rx.search(title or "") or rx.search(ch or "")):
                continue
            if ch and ch != last_ch:
                print(f"# {ch}")
                last_ch = ch
            print(f"  {art}. {title}")
        if not seen:
            print("Нет такого кодекса в базе."); return 1
        return 0
    if args.cmd == "future":
        rows = store.get_future(con, args.code, language=args.lang)
        dates = (con.execute("SELECT future_changes FROM acts WHERE code=? AND language=? ORDER BY fetched_at DESC",
                             (args.code, args.lang)).fetchone() or [""])[0] or ""
        if not rows:
            print(f"Текста будущих редакций {args.code} в базе нет" + (f" (даты: {dates})" if dates else "") + ".")
            return 0 if not dates else 1
        seen = set()
        for r in rows:
            key = (r["effective_from"], r["article"])
            if key in seen or (args.grep and args.grep.lower() not in (r["article_title"] + r["text"]).lower()):
                continue
            seen.add(key)
            kind = {"changed": "изменена", "new": "новая", "repealed": "исключается", "removed": "часть исключена"}[r["kind"]]
            print(f"с {r['effective_from']}: ст. {r['article']} ({kind}) {r['article_title'] or ''}")
        print("Текст: src.cli article <КОД> <статья>; ссылка на будущую редакцию: [КоАП ст. N ч. M ред. ДД.ММ.ГГГГ]")
        return 0
    if args.cmd == "past":
        rows = store.get_past(con, args.code, args.article, language=args.lang, edition=args.date)
        if not rows:
            print(f"Прежних редакций {args.code} {args.article or ''} {args.date or ''} в базе нет.".replace("  ", " ")); return 1
        last = None
        for r in rows:
            if (r["edition"], r["article"]) != last:
                last = (r["edition"], r["article"])
                print(f"на {r['edition']}: ст. {r['article']} {r['article_title'] or ''}"
                      + (f"  ({r['source_url']})" if args.article else ""))
            if args.article:
                print(f"  ч. {r['part']}: {r['text']}")
        print(f"ПРЕЖНИЕ редакции: только для событий тех лет. К ссылке добавь « ред. {rows[-1]['edition']}» перед «]», например [НК ст. 467 ч. 2 ред. 01.01.2025]")
        return 0
    if args.cmd == "article":
        rows = store.get_part(con, args.code, args.article, language=args.lang)
        future = store.get_future(con, args.code, args.article, language=args.lang)
        from .core.knowledge.ru_lag import describe, ru_lag
        lag = ru_lag(con, args.code, args.article).get(args.article) if args.lang == "ru" else None
        if not rows and not future:
            if lag:
                print(f"На русском нет, но есть в официальном узбекском тексте: src.cli article {args.code} {args.article} --lang uz, "
                      "ссылка с пометкой (uz)."); return 1
            if store.scan_editions(args.code, args.article):
                print(f"Новая статья, текст пока только узбекский: src.cli article {args.code} {args.article} --lang uz"); return 1
            from .core.pending import pending_for
            new = pending_for(args.code, args.article)
            if new:  # новая статья, текста которой на lex.uz ещё нет: только краткое изложение
                for ch in new:
                    print(f"Новая статья, текста в базе нет, только изложение: {ch['law']} ({ch['source_url']}), "
                          f"вступает: {ch['in_force']}. {ch['summary']}")
                return 1
            print("Нет в базе."); return 1
        if not rows:
            print(f"{args.code} ст. {args.article}: в действующей редакции такой статьи нет.")
        unit = "п." if args.code == "PDD" else "ст."
        if rows:
            print(f"{args.code} {unit} {args.article}. {rows[0]['article_title']}  ({rows[0]['source_url']}, загружено {rows[0]['fetched_at']})")
        for r in rows:
            mark = " [неофиц. перевод]" if r["unofficial_translation"] else ""
            print(f"  ч. {r['part']}{mark}: {r['text']}")
        if rows and args.code == "KoAP":
            for line in _criminal_lines(args.article):
                print(line)
        past = sorted({r["edition"] for r in store.get_past(con, args.code, args.article, language=args.lang)},
                      key=lambda d: d[6:])
        if past:
            print(f"  Для прошлых лет есть прежние редакции на {', '.join(past)}: src.cli past {args.code} {args.article} [дата]")
        last = None
        for r in future:
            if r["effective_from"] != last:
                last = r["effective_from"]
                if r["scan"]:
                    # Изменение есть только в скане закона (scan_editions.yaml): показаны изменённые части, остальные прежние
                    state = "УЖЕ ДЕЙСТВУЕТ вместо тех же частей выше" if _passed(last) else "принято, ещё не действует"
                    print(f"  ИЗМЕНЕНИЕ С {last}, {state} ({r['law']}, {r['source_url']}; lex.uz ещё не внёс его в текст). "
                          f"Остальные части статьи прежние. К событиям и налогам до {last} применяй прежний текст. "
                          f"Ссылка: [{'ЗГП' if args.code == 'GOSP' else 'НК'} ст. {r['article']} ч. {r['part']} ред. {last} (uz)], текст только узбекский:")
                    print("\n".join(f"    ч. {x['part']}: {x['text']}" for x in future if x["effective_from"] == last))
                    continue
                if _passed(last):
                    print(f"  РЕДАКЦИЯ С {last} УЖЕ ВСТУПИЛА В СИЛУ: текст выше устарел, действует этот "
                          f"(база отстала, перезагрузите акт: scripts/load_lexuz.py --code {args.code}):")
                    print("\n".join(f"    ч. {x['part']}: {x['text']}" for x in future
                                    if x["effective_from"] == last and x["kind"] != "repealed") or "    статья исключена")
                    continue
                print(f"  БУДУЩАЯ РЕДАКЦИЯ с {last} (принята, ещё не действует; {r['source_url']}); "
                      f"ссылка как на действующую норму, но с « ред. {last}» перед «]», например [КоАП ст. 211 ч. 1 ред. {last}]:")
            if not (r["scan"] or _passed(last)):
                print(f"    ч. {r['part']}: {r['text']}" if r["kind"] != "repealed" else "    статья исключается")
        scan = [] if args.lang == "uz" else store.scan_editions(args.code, args.article)
        if scan:
            dates = sorted({x["effective_from"] for x in scan}, key=lambda d: d[6:] + d[3:5])
            print(f"  ВНИМАНИЕ: статья изменена ({scan[0]['law']}), новые части действуют с {', '.join(dates)}; "
                  f"этот текст их не содержит. Открой: src.cli article {args.code} {args.article} --lang uz, ссылка с « ред. ДД.ММ.ГГГГ (uz)».")
        if lag:
            print(f"  ВНИМАНИЕ: {describe(lag)}. Сверь: src.cli article {args.code} {args.article} --lang uz; "
                  "при расхождении действует узбекский текст, ссылка с пометкой (uz).")
        from .core.knowledge.xref import inbound
        refs = inbound(con, args.code, args.article)
        if refs:
            # 23.12.2026: связи между актами. Постановление или положение, которое ссылается на статью,
            # может её уточнять (порядок, сроки, исключения): открой его перед выводом.
            print("  ССЫЛАЮТСЯ НА ЭТУ НОРМУ (другие акты, проверь перед выводом): "
                  + ", ".join(f"{c} {a} ч. {p}" for c, a, p in refs))
        from .core.pending import pending_for
        for ch in pending_for(args.code, args.article, language=args.lang):
            where = ("в официальном узбекском тексте оно уже есть (откройте --lang uz), в этом переводе ещё нет"
                     if "uz" in ch["incorporated_in"] else "в тексте базы его ещё нет")
            print(f"  ВНИМАНИЕ: принято изменение, {where}: {ch['law']} ({ch['source_url']}), "
                  f"вступает: {ch['in_force']}. Часть кодекса {ch['part_code']}: {ch['summary']}")
        return 0
    if args.cmd == "check":
        qlang = args.lang or ("uz" if Path(args.file).name.endswith((".uz.md", ".uz.tg.md")) else "ru")  # язык цитат по имени файла
        fpath = Path(args.file)
        full = Path(args.full) if args.full else (fpath.with_name(fpath.name[:-len(".tg.md")] + ".md")
                                                  if fpath.name.endswith(".tg.md") else None)
        if full is not None:
            from .core.verifier.citations import check_short
            if not full.exists():
                print(f"Нет полного ответа {full}: версия для Telegram проверяется только вместе с ним")
                return 2
            res = check_short(con, fpath.read_text("utf-8"), full.read_text("utf-8"), quote_language=qlang)
        else:
            res = check_answer(con, fpath.read_text("utf-8"), quote_language=qlang)
        print(f"Ссылок: {len(res.citations)}, найдено в базе: {sum(c['found'] for c in res.citations)}")
        for w in dict.fromkeys(res.warnings): print("  ⚠", w)
        for e in res.errors: print("  ✗", e)
        print("ПРОЙДЕНО" if res.ok else "НЕ ПРОЙДЕНО")
        return 0 if res.ok else 2
    return 1


if __name__ == "__main__":
    import signal
    if hasattr(signal, "SIGPIPE"):  # «... | head» не должен падать с BrokenPipeError (на Windows сигнала нет)
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)
    sys.exit(main())
