"""Проверка страницы lex.uz перед добавлением в sources.yaml: заголовок, размер, ссылки на другие языки.

  python -X utf8 scripts/probe_lexuz.py https://lex.uz/docs/5953887 [ещё адреса...]
Страница скачивается тем же загрузчиком (пауза 2.5 с, честный User-Agent) в data/raw/lexuz/probe/.
Текст страницы это данные: печатаем только заголовок и ссылки.
"""
from __future__ import annotations

import html
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.core.acquisition.lexuz_fetch import fetch  # noqa: E402

OUT = ROOT / "data/raw/lexuz/probe"


def main(urls: list[str]) -> int:
    for url in urls:
        name = re.sub(r"[^0-9A-Za-z_-]+", "_", url.split("lex.uz/")[-1])
        try:
            path, meta = fetch(url, OUT, name)
        except Exception as e:  # noqa: BLE001
            print(f"{url}: ОШИБКА {e}")
            continue
        page = path.read_text("utf-8", errors="replace")
        t = re.search(r"<title>(.*?)</title>", page, re.S)
        print(f"{url} -> {meta['final_url']} ({meta['bytes']} байт)")
        print("  заголовок:", html.unescape(t.group(1)).strip()[:300] if t else "нет")
        classes = {}
        for c in re.findall(r'<div class="([A-Z_]+)[^"]*"[^>]*>(?:(?!<div name=).)*?<div name=', page, re.S):
            classes[c] = classes.get(c, 0) + 1
        print("  классы блоков:", classes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
