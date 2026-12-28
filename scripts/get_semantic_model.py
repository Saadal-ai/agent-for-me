"""Скачать модель для поиска по смыслу (intfloat/multilingual-e5-small, ONNX) в models/e5-small/.

Разрешено владельцем 23.12.2026 (карточка «Да, скачать модель»). Источник официальный: huggingface.co.
python -X utf8 scripts/get_semantic_model.py, затем python -X utf8 scripts/build_embeddings.py
"""
from __future__ import annotations

import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://huggingface.co/intfloat/multilingual-e5-small/resolve/main/"
FILES = {"onnx/model.onnx": "model.onnx", "tokenizer.json": "tokenizer.json"}
UA = "agent-for-me personal legal assistant (model download)"


def main() -> int:
    out = ROOT / "models" / "e5-small"
    out.mkdir(parents=True, exist_ok=True)
    for src, name in FILES.items():
        dst = out / name
        if dst.exists() and dst.stat().st_size > 1_000_000:
            print(f"{name}: уже есть")
            continue
        req = urllib.request.Request(BASE + src, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=120) as r, open(dst.with_suffix(".part"), "wb") as f:
            while chunk := r.read(1 << 20):
                f.write(chunk)
        dst.with_suffix(".part").replace(dst)
        print(f"{name}: {dst.stat().st_size // 1_000_000} МБ")
        time.sleep(2)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
