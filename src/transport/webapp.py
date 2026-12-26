"""Мини-приложение Telegram (Mini App): разбор данных из приложения без сети и без модели.

Страница `webapp/` открывается кнопкой клавиатуры бота и отдаёт данные через Telegram.WebApp.sendData:
бот получает их как сообщение с `web_app_data` (long polling, открытых портов нет).
Данные приходят от клиента владельца, но всё равно проверяются строго: только известные поля и типы,
вопрос идёт в ту же очередь, что и обычный текст, расчёт делает тот же код, что и `src.cli calc`.
"""
from __future__ import annotations

import json
from datetime import date

MAX_BYTES = 4096  # предел Telegram для sendData
MAX_QUESTION = 2000
AGENTS = {"auto": None, "legal": "/legal", "finance": "/finance"}
TOPIC_MAX = 40


class WebAppError(ValueError):
    pass


def _int(v, name: str, lo: int = 0, hi: int = 10**13) -> int:
    if isinstance(v, bool):
        raise WebAppError(f"{name}: нужно число")
    if isinstance(v, str):
        v = v.replace(" ", "").replace(" ", "")
        if not v.isdigit():
            raise WebAppError(f"{name}: нужно целое число")
        v = int(v)
    if not isinstance(v, int) or not lo <= v <= hi:
        raise WebAppError(f"{name}: число от {lo} до {hi}")
    return v


def _float(v, name: str, lo: float = 0, hi: float = 10**7) -> float:
    if isinstance(v, bool):
        raise WebAppError(f"{name}: нужно число")
    try:
        x = float(str(v).replace(",", ".").replace(" ", ""))
    except ValueError:
        raise WebAppError(f"{name}: нужно число") from None
    if not lo <= x <= hi:
        raise WebAppError(f"{name}: число от {lo} до {hi}")
    return x


def _date(v, name: str) -> date:
    try:
        return date.fromisoformat(str(v))
    except ValueError:
        raise WebAppError(f"{name}: нужна дата ГГГГ-ММ-ДД") from None


def _choice(v, name: str, allowed: tuple[str, ...]) -> str:
    if v not in allowed:
        raise WebAppError(f"{name}: одно из {', '.join(allowed)}")
    return v


def _bool(v) -> bool:
    return v is True


def _penya(f):
    from ..core.tools import personal_tax as pt
    return pt.penya(_int(f.get("unpaid"), "недоимка"), _date(f.get("due"), "срок уплаты"),
                    _date(f.get("paid"), "дата уплаты"))


def _ndfl(f):
    from ..core.tools import personal_tax as pt
    return pt.ndfl(_int(f.get("income"), "доход"),
                   kind=_choice(f.get("kind", "general"), "вид дохода", ("general", "dividends_interest")))


def _property(f):
    from ..core.tools import personal_tax as pt
    return pt.property_tax(_int(f.get("value"), "кадастровая стоимость"), _float(f.get("area"), "площадь"),
                           in_city=not _bool(f.get("village")), months=_int(f.get("months", 12), "месяцев", 1, 12))


def _payroll(f):
    from ..core.tools import business_tax as bt
    return bt.payroll(_int(f.get("gross"), "начислено"),
                      category=_choice(f.get("category", "general"), "категория", ("general", "budget")))


def _turnover(f):
    from ..core.tools import business_tax as bt
    cats = ("general", "retail_city", "retail_other", "retail_remote", "ip_selfemployed")
    return bt.turnover_tax(_int(f.get("turnover"), "оборот"), category=_choice(f.get("category", "general"),
                                                                                "категория", cats))


def _vat_from_gross(f):
    from ..core.tools import business_tax as bt
    return bt.vat_from_gross(_int(f.get("gross"), "сумма с НДС"))


def _alimony(f):
    from ..core.tools import family
    return family.child_support(_int(f.get("income"), "доход в месяц"), _int(f.get("children"), "детей", 1, 20),
                                date.today())


TITLES_UZ = {"penya": "Soliq kechiktirilgani uchun penya", "ndfl": "JShDS", "property": "Jismoniy shaxslar mol-mulk solig'i",
             "payroll": "Qo'lga tegadigan ish haqi va ish beruvchi xarajatlari", "turnover": "Oylik aylanmadan soliq",
             "vat-from-gross": "Summadagi QQS", "alimony": "Bolalar uchun aliment"}
WORDS = {"ru": ("Итого", "Формула", "Нормы", "сум", "Расчёт сделан кодом. Не проверено специалистом."),
         "uz": ("Jami", "Formula", "Normalar", "so'm", "Hisob kod bilan bajarildi. Mutaxassis tekshirmagan.")}

# имя → (название для ответа, функция); те же функции, что у `src.cli calc`
CALCS = {
    "penya": ("Пеня за просрочку налога", _penya),
    "ndfl": ("НДФЛ", _ndfl),
    "property": ("Налог на имущество физлиц", _property),
    "payroll": ("Зарплата «на руки» и расходы работодателя", _payroll),
    "turnover": ("Налог с оборота за месяц", _turnover),
    "vat-from-gross": ("НДС в сумме", _vat_from_gross),
    "alimony": ("Алименты на детей", _alimony),
}


def parse(raw: str) -> dict:
    """Строгий разбор данных из приложения. Ошибка: WebAppError с понятным текстом."""
    if not raw or len(raw.encode("utf-8")) > MAX_BYTES:
        raise WebAppError("пустые или слишком большие данные")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        raise WebAppError("данные не JSON") from None
    if not isinstance(data, dict) or data.get("v") != 1:
        raise WebAppError("неизвестная версия данных")
    kind = data.get("type")
    if kind == "ask":
        text = data.get("text")
        if not isinstance(text, str) or not text.strip():
            raise WebAppError("пустой вопрос")
        text = " ".join(text.split())  # без переводов строк: в очереди одна строка вопроса
        if len(text) > MAX_QUESTION:
            raise WebAppError(f"вопрос длиннее {MAX_QUESTION} символов")
        if text.startswith("/"):
            text = text.lstrip("/")  # из приложения приходит только вопрос, не команда бота
        agent = data.get("agent", "auto")
        if agent not in AGENTS:
            raise WebAppError("неизвестный агент")
        topic = data.get("topic")
        topic = topic[:TOPIC_MAX] if isinstance(topic, str) else None
        return {"type": "ask", "text": text, "agent": agent, "topic": topic}
    if kind == "calc":
        name = data.get("calc")
        fields = data.get("fields")
        if name not in CALCS:
            raise WebAppError("неизвестный калькулятор")
        if not isinstance(fields, dict):
            raise WebAppError("нет полей расчёта")
        lang = data.get("lang") if data.get("lang") in WORDS else "ru"
        return {"type": "calc", "calc": name, "fields": fields, "lang": lang}
    raise WebAppError("неизвестный тип данных")


def _sp(n: int) -> str:
    return f"{n:,}".replace(",", " ")


def run_calc(name: str, fields: dict, lang: str = "ru") -> str:
    """Расчёт кодом и текст ответа. Числа только из кода (CLAUDE.md, финансовый агент)."""
    title, fn = CALCS[name]
    total, formula, cites, cur, footer = WORDS.get(lang, WORDS["ru"])
    if lang == "uz":
        title = TITLES_UZ[name]
    try:
        res = fn(fields)
    except WebAppError:
        raise
    except (ValueError, KeyError) as e:
        raise WebAppError(str(e)) from None
    lines = [f"🧮 {title}", f"{total}: {_sp(res.amount)} {cur}", f"{formula}: {res.formula}"]
    for when, x in res.schedule:
        lines.append(f"  {when}: {_sp(x)} {cur}")
    if res.cites:
        lines.append(f"{cites}: " + ", ".join(res.cites))
    lines += [f"⚠ {w}" for w in res.warnings]
    lines.append(footer)
    return "\n".join(lines)


def ask_command(item: dict) -> str:
    """Вопрос из приложения → текст для обычного handle_text (та же очередь, анонимизация, маршрут)."""
    prefix = AGENTS[item["agent"]]
    return f"{prefix} {item['text']}" if prefix else item["text"]


def echo(command: str) -> str:
    """Вопрос из приложения обычным сообщением: sendData оставляет в чате только служебную строку без текста."""
    for prefix in filter(None, AGENTS.values()):
        command = command.removeprefix(prefix + " ")
    return f"📱 Вопрос из приложения:\n{command}"


def handle(raw: str) -> tuple[str, str]:
    """("ask", текст для handle_text) или ("reply", готовый ответ). Модель не нужна."""
    try:
        item = parse(raw)
        if item["type"] == "calc":
            return "reply", run_calc(item["calc"], item["fields"], item["lang"])
        return "ask", ask_command(item)
    except WebAppError as e:
        return "reply", f"Приложение прислало неверные данные: {e}. Проверьте поля и попробуйте ещё раз."
