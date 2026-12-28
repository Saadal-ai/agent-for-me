"""Построить векторы фрагментов базы для поиска по смыслу (src/core/retrieval/semantic.py).

python -X utf8 scripts/build_embeddings.py [--lang ru|uz]
Нужны models/e5-small/model.onnx и tokenizer.json. Первый раз около 40 минут на 4 ядрах, потом считает только новые фрагменты.
"""
from __future__ import annotations

import argparse
import hashlib
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.core.knowledge import store  # noqa: E402
from src.core.retrieval import semantic  # noqa: E402


def _h(text: str) -> int:
    return int.from_bytes(hashlib.blake2b(text.encode("utf-8"), digest_size=8).digest(), "little", signed=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lang", choices=["ru", "uz"], action="append")
    ap.add_argument("--full", action="store_true", help="пересчитать все векторы заново")
    a = ap.parse_args()
    if not semantic.available():
        print("Нет модели в models/e5-small (model.onnx, tokenizer.json): поиск по смыслу выключен.")
        return 1
    con = store.connect()
    for lang in a.lang or ["ru", "uz"]:
        rows = con.execute("SELECT id, article_title, text FROM fragments WHERE language=? ORDER BY id", (lang,)).fetchall()
        e_p, i_p = semantic.EMB_DIR / f"emb_{lang}.npy", semantic.EMB_DIR / f"emb_{lang}_ids.npy"
        h_p = semantic.EMB_DIR / f"emb_{lang}_hash.npy"
        texts_all = [semantic.passage_text(r["article_title"], r["text"]) for r in rows]
        hashes = [_h(t) for t in texts_all]
        old = {}
        if e_p.exists() and h_p.exists() and not a.full:
            # дозаполнение по хешу текста: после перезагрузки акта id меняются, текст обычно нет
            old = dict(zip(np.load(h_p).tolist(), np.load(e_p)))
        todo = [i for i, h in enumerate(hashes) if h not in old]
        texts = [texts_all[i] for i in todo]
        t0, new = time.time(), []
        for i in range(0, len(texts), 2048):
            new.append(semantic.embed(texts[i:i + 2048]))
            print(f"{lang}: {min(i + 2048, len(texts))}/{len(texts)} за {time.time() - t0:.0f} с", flush=True)
        fresh = dict(zip([hashes[i] for i in todo], np.vstack(new))) if new else {}
        ids = [r["id"] for r in rows]
        mat = np.vstack([fresh[h] if h in fresh else old[h] for h in hashes]) if ids else np.zeros((0, 384))
        np.save(e_p, mat.astype(np.float16))
        np.save(i_p, np.array(ids, dtype=np.int64))
        np.save(h_p, np.array(hashes, dtype=np.int64))
        print(f"{lang}: векторов {len(ids)}, новых {len(todo)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
