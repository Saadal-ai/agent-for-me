"""Исследовательский сервис без модели (PLATFORM.md, раздел 9): кандидаты в источники и запросы владельцу.

Смысловую часть (что искать, какие источники закрывают пробел) делает субагент `research`
(.claude/agents/research.md) и пишет JSON по схеме ниже. Этот модуль только проверяет JSON кодом
и применяет правила:
- кандидат с домена из whitelist_T1 (config/trust_tiers.yaml) принимается сам, остальные ждут «да/нет»
  владельца в дайджесте (карточка kind=source);
- запрос владельцу (kind=request): не чаще раза в 14 дней по одной теме, «нет» запоминается навсегда,
  в одном дайджесте не больше 3 запросов (review_queue.digest_cards).
Ничего не скачивает: загрузку делают скрипты (lexuz-load) после принятия.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

import yaml

CANDIDATES_JSON = Path("knowledge/source_candidates.json")
CANDIDATES_MD = Path("knowledge/source_candidates.md")
REQUESTS_JSON = Path("learning/owner_requests.json")
TIERS = Path("config/trust_tiers.yaml")
TOPIC_COOLDOWN_DAYS = 14

SOURCE_FIELDS = {"url": 300, "gives": 300, "tier": 2, "terms": 200, "risk": 200, "why": 300}
REQUEST_FIELDS = {"topic": 80, "need": 300, "why": 300, "substitutes": 300, "urgency": 10}
URGENCY = {"low", "medium", "high"}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _read_json(path: Path, default):
    return json.loads(path.read_text("utf-8")) if path.exists() else default


def _write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), "utf-8")
    os.replace(tmp, path)


def _id(prefix: str, key: str) -> str:
    return f"{prefix}-{hashlib.sha256(key.encode('utf-8')).hexdigest()[:10]}"


def topic_key(topic: str) -> str:
    return re.sub(r"\s+", " ", topic.strip().lower())


def domain_of(url: str) -> str:
    host = (urlparse(url).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def whitelist(root: Path) -> list[str]:
    data = yaml.safe_load((root / TIERS).read_text("utf-8")) or {}
    return [d.lower() for d in data.get("whitelist_T1", [])]


def is_whitelisted(url: str, wl: list[str]) -> bool:
    host = domain_of(url)
    return any(host == d or host.endswith("." + d) for d in wl)


# ---------- проверка JSON субагента ----------

def validate(data) -> tuple[list[dict], list[dict], list[str]]:
    """→ (sources, requests, ошибки). Лишние поля, не те типы, длины, не https: отклоняется элемент."""
    errors: list[str] = []
    if not isinstance(data, dict) or set(data) - {"sources", "requests"}:
        return [], [], ["корень: только объект с ключами sources и requests"]
    out = {"sources": [], "requests": []}
    for key, fields in (("sources", SOURCE_FIELDS), ("requests", REQUEST_FIELDS)):
        items = data.get(key, [])
        if not isinstance(items, list):
            errors.append(f"{key}: нужен список"); continue
        for n, it in enumerate(items[:20]):
            if not isinstance(it, dict) or set(it) != set(fields):
                errors.append(f"{key}[{n}]: поля должны быть ровно {sorted(fields)}"); continue
            if any(not isinstance(it[f], str) or not it[f].strip() or len(it[f]) > mx for f, mx in fields.items()):
                errors.append(f"{key}[{n}]: пустое или слишком длинное поле"); continue
            if key == "sources":
                if urlparse(it["url"]).scheme != "https" or not domain_of(it["url"]):
                    errors.append(f"{key}[{n}]: адрес должен быть https"); continue
                if it["tier"] not in {"T1", "T2", "T3", "T4"}:
                    errors.append(f"{key}[{n}]: уровень T1..T4"); continue
            elif it["urgency"] not in URGENCY:
                errors.append(f"{key}[{n}]: срочность low|medium|high"); continue
            out[key].append({f: it[f].strip() for f in fields})
    return out["sources"], out["requests"], errors


# ---------- кандидаты в источники ----------

def render_candidates(root: Path) -> None:
    items = _read_json(root / CANDIDATES_JSON, [])
    lines = ["# Кандидаты в источники (PLATFORM.md, раздел 9)", "",
             "Файл собирается кодом из source_candidates.json. T1 с доменов белого списка принимается сам,",
             "остальное ждёт «да/нет» владельца в дайджесте.", "",
             "| id | статус | уровень | адрес | что даёт | условия | риск | зачем |", "|---|---|---|---|---|---|---|---|"]
    for c in items:
        cells = [c["id"], c["status"], c["tier"], c["url"], c["gives"], c["terms"], c["risk"], c["why"]]
        lines.append("| " + " | ".join(x.replace("|", "/").replace("\n", " ") for x in cells) + " |")
    (root / CANDIDATES_MD).write_text("\n".join(lines) + "\n", "utf-8")


def propose_source(root: Path, src: dict, reviews) -> dict:
    items = _read_json(root / CANDIDATES_JSON, [])
    url = src["url"].rstrip("/").lower()
    # адрес без пути (https://lex.uz/: номер документа найдёт скрипт) не отличает акты: ключ по названию
    key = url if urlparse(url).path.strip("/") else f"{url}|{src['why'][:120].lower()}"
    cid = _id("src", key)
    for c in items:
        if c["id"] == cid:
            return c  # уже есть: решение не сбрасываем
    auto = src["tier"] == "T1" and is_whitelisted(src["url"], whitelist(root))
    item = {"id": cid, **src, "domain": domain_of(src["url"]),
            "status": "accepted_auto" if auto else "pending", "created": _now().isoformat(timespec="seconds")}
    items.append(item)
    _write_json(root / CANDIDATES_JSON, items)
    if not auto:
        reviews.add(cid, kind="source", title=f"Новый источник ({src['tier']}): {item['domain']}",
                    summary=f"{src['gives']}\nЗачем: {src['why']}\nУсловия: {src['terms']}\nРиск: {src['risk']}",
                    ref=src["url"])
    render_candidates(root)
    return item


# ---------- запросы владельцу ----------

def request_owner(root: Path, req: dict, reviews, now: datetime | None = None) -> tuple[dict | None, str]:
    """→ (карточка или None, причина). Правила: «нет» навсегда, тема не чаще раза в 14 дней."""
    now = now or _now()
    hist = _read_json(root / REQUESTS_JSON, {"topics": {}})
    key = topic_key(req["topic"])
    t = hist["topics"].get(key)
    if t and t.get("declined"):
        return None, "владелец уже ответил «нет» по этой теме"
    if t and now - datetime.fromisoformat(t["last_asked"]) < timedelta(days=TOPIC_COOLDOWN_DAYS):
        return None, f"по этой теме уже спрашивали меньше {TOPIC_COOLDOWN_DAYS} дней назад"
    rid = _id("req", f"{key}|{now.date().isoformat()}")
    card = reviews.add(rid, kind="request", title=f"Нужен материал: {req['topic']}",
                       summary=(f"Что: {req['need']}\nЗачем: {req['why']}\nЗамены: {req['substitutes']}\n"
                                f"Срочность: {req['urgency']}. «Да» значит пришлю или поищу; «нет» больше не спрошу."),
                       ref=key)
    hist["topics"][key] = {"last_asked": now.isoformat(timespec="seconds"), "declined": False, "card": rid}
    _write_json(root / REQUESTS_JSON, hist)
    return card, "поставлен в дайджест"


def apply_decision(root: Path, item: dict) -> None:
    """Решение владельца по карточке source/request (вызывается из ReviewQueue.decide)."""
    if item["kind"] == "source":
        items = _read_json(root / CANDIDATES_JSON, [])
        for c in items:
            if c["id"] == item["id"]:
                c["status"] = "accepted_owner" if item["status"] == "approved" else "rejected_owner"
        _write_json(root / CANDIDATES_JSON, items)
        render_candidates(root)
    elif item["kind"] == "request" and item["status"] == "rejected":
        hist = _read_json(root / REQUESTS_JSON, {"topics": {}})
        t = hist["topics"].setdefault(item["ref"], {"last_asked": _now().isoformat(timespec="seconds")})
        t["declined"] = True
        _write_json(root / REQUESTS_JSON, hist)


def apply_file(root: Path, path: Path, reviews) -> dict:
    """JSON субагента research → кандидаты и запросы. Ошибки схемы не применяются, а перечисляются."""
    try:
        data = json.loads(path.read_text("utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        return {"errors": [f"не JSON: {e}"], "sources": [], "requests": []}
    sources, requests, errors = validate(data)
    res = {"errors": errors, "sources": [], "requests": []}
    for s in sources:
        c = propose_source(root, s, reviews)
        res["sources"].append((c["id"], c["status"], c["url"]))
    for r in requests:
        card, why = request_owner(root, r, reviews)
        res["requests"].append((r["topic"], why))
    return res
