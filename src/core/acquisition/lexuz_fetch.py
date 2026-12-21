"""Загрузка страниц lex.uz без модели (CLAUDE.md, раздел 4, п. 1).

Правила: пауза между запросами не меньше 2 секунд, честный User-Agent,
по одному запросу за раз. Сохраняем инертный HTML в data/raw/ и метаданные рядом.
"""
from __future__ import annotations

import hashlib
import json
import ssl
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

USER_AGENT = "PersonalLegalAgent/0.1 (personal, non-commercial; respects robots.txt)"
MIN_DELAY_S = 2.5
_last_request = 0.0


def _ssl_context() -> ssl.SSLContext:
    """Проверка сертификата всегда включена. На Windows цепочка lex.uz не собирается
    из встроенного набора Python, поэтому берём хранилище ОС через truststore (PyPI)."""
    try:
        import truststore
        return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    except ImportError:
        return ssl.create_default_context()


class FetchError(RuntimeError):
    pass


RETRIES = 3          # всего попыток при сетевом сбое (обрыв соединения, таймаут); не при ответе сервера
RETRY_PAUSE_S = 10   # пауза перед повтором растёт: 10, 20 с


def _get(url: str, timeout: int):
    global _last_request
    wait = MIN_DELAY_S - (time.monotonic() - _last_request)
    if wait > 0:
        time.sleep(wait)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_ssl_context()) as r:
            return r.read(), r.geturl(), r.status
    finally:
        _last_request = time.monotonic()


def fetch(url: str, out_dir: Path, name: str, *, timeout: int = 120) -> tuple[Path, dict]:
    for attempt in range(1, RETRIES + 1):
        try:
            body, final_url, status = _get(url, timeout)
            break
        except urllib.error.HTTPError:
            raise  # сервер ответил ошибкой: не долбим повторами
        except (urllib.error.URLError, ConnectionError, TimeoutError) as e:
            if attempt == RETRIES:
                raise FetchError(f"{url}: сеть недоступна после {RETRIES} попыток ({e})") from e
            time.sleep(RETRY_PAUSE_S * attempt)
    if status != 200 or "404" in final_url:
        raise FetchError(f"{url}: статус {status}, итоговый адрес {final_url}")
    if len(body) < 50_000:
        raise FetchError(f"{url}: подозрительно маленькая страница ({len(body)} байт)")
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{name}.html"
    path.write_bytes(body)
    meta = {
        "url": url,
        "final_url": final_url,
        "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "sha256": hashlib.sha256(body).hexdigest(),
        "bytes": len(body),
    }
    (out_dir / f"{name}.meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), "utf-8")
    return path, meta
