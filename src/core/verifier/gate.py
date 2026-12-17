"""Ворота перед отправкой ответа из Telegram (PLATFORM.md, раздел 11).

Агент обязан пройти оба слоя проверки (skill verify-answer), но фоновый запуск мог их пропустить
(не хватило ходов, ошибка). Поэтому бот сам, без модели:
1. ещё раз проверяет ссылки и цитаты кодом (`check_answer`);
2. читает вердикт смысловой проверки, который агент обязан записать в `work/verify/<id>.json`
   (`{"verdict": "pass"|"fail", "issues": [...], "rounds": N}`).
Что не прошло, владелец видит первой строкой ответа. Итог пишется в задачу (`verification`).
"""
from __future__ import annotations

import json
from pathlib import Path

VERIFY_DIR = Path("work") / "verify"

NOTES = {
    "ru": {
        "check_fail": "⚠ Проверка ссылок кодом не пройдена ({n}): часть ссылок или цитат может быть неточной.",
        "no_verdict": "⚠ Смысловая проверка не выполнена: сверяйте выводы с текстом норм сами.",
        "fail": "⚠ Проверяющий нашёл замечания ({n}), агент их не исправил:",
        "ok": "✓ Ссылки проверены кодом, смысл сверен проверяющим.",
    },
    "uz": {
        "check_fail": "⚠ Havolalarni kod bilan tekshirish o'tmadi ({n}): ba'zi havola yoki iqtiboslar noaniq bo'lishi mumkin.",
        "no_verdict": "⚠ Mazmun tekshiruvi bajarilmadi: xulosalarni normalar matni bilan o'zingiz solishtiring.",
        "fail": "⚠ Tekshiruvchi kamchiliklar topdi ({n}), agent ularni tuzatmadi:",
        "ok": "✓ Havolalar kod bilan, mazmuni tekshiruvchi tomonidan tekshirildi.",
    },
}


def read_verdict(root: Path, task_id: str) -> dict | None:
    p = root / VERIFY_DIR / f"{task_id}.json"
    try:
        data = json.loads(p.read_text("utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("verdict") not in ("pass", "fail"):
        return None
    issues = data.get("issues") if isinstance(data.get("issues"), list) else []
    return {"verdict": data["verdict"], "issues": issues, "rounds": data.get("rounds")}


def code_check(root: Path, answer: str, language: str) -> dict:
    """Повторная проверка ссылок кодом. Нет базы (тесты, первая установка): пропуск, не ошибка."""
    from ..knowledge import store
    from .citations import check_answer
    db = root / store.DEFAULT_DB
    if not db.exists():
        return {"status": "no_db", "errors": []}
    con = store.connect(db)
    try:
        res = check_answer(con, answer, quote_language="uz" if language == "uz" else "ru")
    finally:
        con.close()
    return {"status": "pass" if res.ok else "fail", "errors": res.errors[:10]}


def gate(root: Path, task_id: str, answer: str, *, language: str = "ru") -> tuple[str, dict]:
    """Ответ с пометками для владельца и итог проверки для задачи."""
    lang = "uz" if language == "uz" else "ru"
    t = NOTES[lang]
    chk = code_check(root, answer, lang)
    ver = read_verdict(root, task_id)
    info = {"check": chk["status"], "check_errors": len(chk["errors"]),
            "verifier": ver["verdict"] if ver else "missing",
            "verifier_issues": len(ver["issues"]) if ver else None,
            "verifier_rounds": ver["rounds"] if ver else None}
    head = []
    if chk["status"] == "fail":
        head.append(t["check_fail"].format(n=len(chk["errors"])))
    if ver is None:
        head.append(t["no_verdict"])
    elif ver["verdict"] == "fail":
        head.append(t["fail"].format(n=len(ver["issues"])))
        for it in ver["issues"][:3]:
            if isinstance(it, dict):
                claim = str(it.get("claim", ""))[:120]
                problem = str(it.get("problem", ""))[:160]
                head.append(f"• {claim}: {problem}" if claim else f"• {problem}")
    if head:
        return "\n".join(head) + "\n\n" + answer, info
    if chk["status"] == "pass" and ver and ver["verdict"] == "pass":
        return answer.rstrip() + "\n\n" + t["ok"], info
    return answer, info


def pick_short(root: Path, task_id: str, full: str, *, language: str = "ru") -> tuple[str, dict]:
    """Что отправить владельцу: короткую версию outbox/<id>.tg.md, если она есть и код сверил её
    с полным ответом (числа и ссылки только из полного); иначе полный ответ. Полный доступен по /full."""
    p = root / "outbox" / f"{task_id}.tg.md"
    if not p.exists():
        return full, {"short": "missing"}
    short = p.read_text("utf-8")
    from ..knowledge import store
    db = root / store.DEFAULT_DB
    if not db.exists():
        return short, {"short": "no_db"}
    from .citations import check_short
    con = store.connect(db)
    try:
        res = check_short(con, short, full, quote_language="uz" if language == "uz" else "ru")
    finally:
        con.close()
    if not res.ok:
        return full, {"short": "fail", "short_errors": res.errors[:5]}
    return short, {"short": "pass"}
