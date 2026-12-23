"""Список мест, где русский текст lex.uz отстаёт от узбекского: python -X utf8 scripts/ru_lag.py > docs/RU_LAG.md
Считается из базы (src/core/knowledge/ru_lag.py). Запускай после загрузки или обновления актов."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.core.knowledge import store  # noqa: E402
from src.core.knowledge.ru_lag import describe, ru_lag  # noqa: E402


def main() -> int:
    con = store.connect()
    found = {code: ru_lag(con, code) for (code,) in con.execute("SELECT DISTINCT code FROM fragments ORDER BY code").fetchall()}
    found = {c: v for c, v in found.items() if v}
    print("# Где русский текст lex.uz отстаёт от узбекского\n")
    print("Создано `scripts/ru_lag.py`, руками не править. Это признаки, а не доказанные расхождения: "
          "открой узбекский текст и сверь. Проверенные исключения: `knowledge/reference/ru_lag.yaml`.\n")
    print(f"Статей и пунктов: {sum(map(len, found.values()))}, актов: {len(found)}.\n")
    for code, arts in found.items():
        print(f"## {code}\n")
        for art, info in arts.items():
            print(f"- {art}: {describe(info).split(':', 1)[1].strip()}")
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
