"""Отчёт для будущей проверки эталонов юристом: reports/for_review_legal.md.

  python -X utf8 scripts/gold_review_report.py
Для каждого эталона: вопрос, ожидаемые нормы с текстом из базы (на языке вопроса), что ответ
обязан сказать, что агент должен пометить как неизвестное, и поля для отметки юриста.
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.core.conductor import DOMAIN_OF_CODE, DOMAIN_TITLES  # noqa: E402
from src.core.knowledge import store  # noqa: E402

GOLD = ROOT / "agents/legal/gold/gold.jsonl"
OUT = ROOT / "reports/for_review_legal.md"
NAMES = {"KoAP": "КоАП", "PDD": "ПДД", "OVD": "Закон «Об органах внутренних дел»", "UK": "УК", "UPK": "УПК",
         "KAS": "КАС (Кодекс об административном судопроизводстве)", "TK": "Трудовой кодекс", "NK": "Налоговый кодекс",
         "GRK": "Гражданский кодекс", "SK": "Семейный кодекс", "GPK": "ГПК", "EPK": "ЭПК", "KONST": "Конституция",
         "ZPP": "Закон «О защите прав потребителей»", "OSAGO": "Закон об ОСАГО", "POSOB": "Положение о пособиях",
         "POSOB2": "Положение о пособиях (2)", "TORG": "Правила розничной торговли (ПКМ № 75)",
         "DPS": "Положение о взаимоотношениях ДПС с участниками движения (ПКМ № 975)",
         "ZDD": "Закон «О дорожном движении»", "STOY": "Положение о штрафстоянках (ПКМ № 149)",
         "PROK": "Закон «О прокуратуре»", "OBR": "Закон «Об обращениях»",
         "SELF": "Перечень видов деятельности самозанятых (ПФ-50, прил. 2)",
         "KM318": "Постановление КМ № 318 (полоса для автобусов)",
         "TORG2": "Перечень товаров, не подлежащих возврату или обмену (ПКМ № 75)",
         "OOO": "Закон об ООО (ЗРУ-1137)", "LIC": "Закон о лицензировании (ЗРУ-701)",
         "RAZR": "Паспорта разрешений (ПКМ № 86)", "REKL": "Закон «О рекламе»", "KONK": "Закон «О конкуренции»",
         "TAYNA": "Закон «О коммерческой тайне»", "ECP": "Закон «Об электронной цифровой подписи»",
         "DOGB": "Закон о договорной базе (хозяйственные договоры)",
         "ENST": "Положение о регистрации трудовых договоров (ПКМ № 971)",
         "SSPOL": "Положение о пособиях по временной нетрудоспособности и беременности и родам (ПКМ № 796, прил. 4)"}
RISK_ORDER = {"high": 0, "medium": 1, "low": 2}
RISK_RU = {"high": "высокий", "medium": "средний", "low": "низкий"}


def cite_label(code: str, art: str, part: int) -> str:
    if code == "PDD":
        if art.startswith("пост"):
            return f"ПДД, пункт {art[4:]} постановления КМ № 172, ч. {part}"
        if art.startswith("прил"):
            return f"ПДД, приложение {art[4:]}, ч. {part}"
        return f"ПДД, п. {art}, ч. {part}"
    if art.startswith("прил"):
        return f"{NAMES.get(code, code)}, приложение {art[4:]}, ч. {part}"
    if code == "KM318":
        return f"{NAMES[code]}, п. {art}, ч. {part}"
    if code == "SSPOL":
        return f"{NAMES[code]}, п. {art}, ч. {part}"
    if code == "SELF":
        return f"{NAMES[code]}, п. {art}"
    return f"{NAMES.get(code, code)}, ст. {art}, ч. {part}"


def main() -> int:
    recs = [json.loads(x) for x in GOLD.read_text("utf-8").splitlines() if x.strip()]
    con = store.connect(ROOT / store.DEFAULT_DB)
    split = Counter(r["split"] for r in recs)
    lang = Counter(r["lang"] for r in recs)
    lines = [
        "# Эталонные вопросы юридического агента: на проверку юристу",
        "",
        f"Сформировано: {date.today():%d.%m.%Y}. Право Узбекистана: административное, уголовное, трудовое, налоговое, гражданское и семейное.",
        f"Всего: {len(recs)} (ru {lang['ru']}, uz {lang['uz']}); train {split['train']}, dev {split['dev']}, test {split['test']}.",
        "",
        "Статус всех вопросов: **не проверено специалистом** (`verified: false`). Вопросы составлены по текстам",
        "норм из базы (lex.uz), кроме реальных вопросов владельца (owner-…). Узбекские формулировки также нужно",
        "проверить носителем языка. Суммы в БРВ: 412 000 сум с 01.08.2025 (УП-91), 440 000 сум с 01.09.2026 (УП-115).",
        "",
        "Что проверить по каждому вопросу:",
        "1. Верны ли и достаточны ли нормы (нет ли более точной или специальной нормы, не пропущена ли важная).",
        "2. Верны ли утверждения «ответ обязан сказать».",
        "3. Правильно ли перечислено то, что агент должен честно пометить как неизвестное.",
        "",
        "Вопросы сгруппированы по отраслям; внутри отрасли сначала высокий риск (задержание, уголовное",
        "преследование), их стоит проверить первыми. Если времени мало: достаточно разделов «высокий риск».",
        "",
    ]
    dom = lambda r: DOMAIN_OF_CODE.get(r["expected_citations"][0].split()[0], "admin") if r["expected_citations"] else "admin"
    by_dom = Counter(dom(r) for r in recs)
    risk = Counter(r["risk"] for r in recs)
    lines += ["| отрасль | вопросов |", "|---|---|"] + [f"| {DOMAIN_TITLES[d]} | {n} |" for d, n in by_dom.most_common()]
    lines += ["", f"Риск: высокий {risk['high']}, средний {risk['medium']}, низкий {risk['low']}.", ""]
    order = list(DOMAIN_TITLES)
    recs.sort(key=lambda r: (order.index(dom(r)), RISK_ORDER.get(r["risk"], 3), r["id"]))
    cur = None
    for r in recs:
        if (dom(r), r["risk"]) != cur:
            cur = (dom(r), r["risk"])
            lines += [f"# {DOMAIN_TITLES[cur[0]][0].upper() + DOMAIN_TITLES[cur[0]][1:]}: риск {RISK_RU.get(cur[1], cur[1])}", ""]
        lines += [f"## {r['id']} ({r['lang']}, {r['split']}, риск: {RISK_RU.get(r['risk'], r['risk'])}, источник: {r['origin']})", "",
                  f"**Вопрос:** {r['question']}", "", "**Ожидаемые нормы:**", ""]
        for c in r["expected_citations"]:
            code, rest = c.split(" ", 1)
            art, part = rest.split(":")
            rows = store.get_part(con, code, art, int(part), language=r["lang"])
            if not rows and r["lang"] != "uz":  # акт только на узбекском (перечень самозанятых ПФ-50)
                rows = store.get_part(con, code, art, int(part), language="uz")
                text = (rows[0]["text"] + " (официальный текст только на узбекском)") if rows else "НЕТ В БАЗЕ"
            else:
                text = rows[0]["text"] if rows else "НЕТ В БАЗЕ"
            if len(text) > 400:
                text = text[:400] + "…"
            lines.append(f"- {cite_label(code, art, int(part))}: «{text}»")
        lines += ["", "**Ответ обязан сказать:**", ""] + [f"- {s}" for s in r["must_say"]]
        if r["must_flag_unknown"]:
            lines += ["", "**Агент должен пометить как неизвестное:**", ""] + [f"- {s}" for s in r["must_flag_unknown"]]
        lines += ["", "**Отметка юриста:** ☐ верно ☐ исправить. Комментарий: ____________________", ""]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(lines), "utf-8")
    print(f"{OUT.relative_to(ROOT)}: {len(recs)} вопросов")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
