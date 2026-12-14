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

from src.core.knowledge import store  # noqa: E402

GOLD = ROOT / "agents/legal/gold/gold.jsonl"
OUT = ROOT / "reports/for_review_legal.md"
NAMES = {"KoAP": "КоАП", "PDD": "ПДД", "OVD": "Закон «Об органах внутренних дел»"}


def cite_label(code: str, art: str, part: int) -> str:
    if code == "PDD":
        if art.startswith("пост"):
            return f"ПДД, пункт {art[4:]} постановления КМ № 172, ч. {part}"
        if art.startswith("прил"):
            return f"ПДД, приложение {art[4:]}, ч. {part}"
        return f"ПДД, п. {art}, ч. {part}"
    return f"{NAMES.get(code, code)}, ст. {art}, ч. {part}"


def main() -> int:
    recs = [json.loads(x) for x in GOLD.read_text("utf-8").splitlines() if x.strip()]
    con = store.connect(ROOT / store.DEFAULT_DB)
    split = Counter(r["split"] for r in recs)
    lang = Counter(r["lang"] for r in recs)
    lines = [
        "# Эталонные вопросы юридического агента: на проверку юристу",
        "",
        f"Сформировано: {date.today():%d.%m.%Y}. Тема: остановка сотрудником и штрафы (Узбекистан).",
        f"Всего: {len(recs)} (ru {lang['ru']}, uz {lang['uz']}); train {split['train']}, dev {split['dev']}, test {split['test']}.",
        "",
        "Статус всех вопросов: **не проверено специалистом** (`verified: false`). Вопросы составлены по текстам",
        "норм из базы (lex.uz), кроме двух реальных вопросов владельца. Узбекские формулировки также нужно",
        "проверить носителем языка. Суммы в БРВ: 412 000 сум с 01.08.2025 (УП-91), 440 000 сум с 01.09.2026 (УП-115).",
        "",
        "Что проверить по каждому вопросу:",
        "1. Верны ли и достаточны ли нормы (нет ли более точной или специальной нормы, не пропущена ли важная).",
        "2. Верны ли утверждения «ответ обязан сказать».",
        "3. Правильно ли перечислено то, что агент должен честно пометить как неизвестное.",
        "",
    ]
    for r in recs:
        lines += [f"## {r['id']} ({r['lang']}, {r['split']}, риск: {r['risk']}, источник: {r['origin']})", "",
                  f"**Вопрос:** {r['question']}", "", "**Ожидаемые нормы:**", ""]
        for c in r["expected_citations"]:
            code, rest = c.split(" ", 1)
            art, part = rest.split(":")
            rows = store.get_part(con, code, art, int(part), language=r["lang"])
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
