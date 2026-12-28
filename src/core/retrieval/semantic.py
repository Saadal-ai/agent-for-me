"""Поиск по смыслу (шаг 2 плана владельца; модель разрешена владельцем 23.12.2026).

Модель intfloat/multilingual-e5-small (ONNX) лежит в models/e5-small/ (не в git, 470 МБ):
model.onnx и tokenizer.json с huggingface.co. Векторы фрагментов строит
scripts/build_embeddings.py в knowledge/laws/emb_<язык>.npy (+ _ids.npy). Если модели или
векторов нет, semantic_hits возвращает пустой список и поиск работает только по словам.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
MODEL_DIR = ROOT / "models" / "e5-small"
EMB_DIR = ROOT / "knowledge" / "laws"
MAX_LEN = 128

_sess = _tok = None
_index: dict[str, tuple[np.ndarray, np.ndarray]] = {}


def available() -> bool:
    return (MODEL_DIR / "model.onnx").exists() and (MODEL_DIR / "tokenizer.json").exists()


def _load():
    global _sess, _tok
    if _sess is None:
        import onnxruntime as ort
        from tokenizers import Tokenizer
        _tok = Tokenizer.from_file(str(MODEL_DIR / "tokenizer.json"))
        _tok.enable_truncation(MAX_LEN)
        _tok.enable_padding(pad_id=1, pad_token="<pad>")
        opts = ort.SessionOptions()
        opts.log_severity_level = 3
        _sess = ort.InferenceSession(str(MODEL_DIR / "model.onnx"), opts, providers=["CPUExecutionProvider"])
    return _sess, _tok


def embed(texts: list[str], kind: str = "passage", batch: int = 64) -> np.ndarray:
    """Нормированные векторы (float32). kind: "query" для вопроса, "passage" для текста нормы (правило e5)."""
    sess, tok = _load()
    names = {i.name for i in sess.get_inputs()}
    out = []
    for i in range(0, len(texts), batch):
        enc = tok.encode_batch([f"{kind}: {t}" for t in texts[i:i + batch]])
        ids = np.array([e.ids for e in enc], dtype=np.int64)
        mask = np.array([e.attention_mask for e in enc], dtype=np.int64)
        feed = {"input_ids": ids, "attention_mask": mask}
        if "token_type_ids" in names:
            feed["token_type_ids"] = np.zeros_like(ids)
        h = sess.run(None, feed)[0]  # (batch, seq, dim)
        m = mask[..., None].astype(np.float32)
        v = (h * m).sum(1) / np.maximum(m.sum(1), 1e-9)
        out.append(v / np.linalg.norm(v, axis=1, keepdims=True))
    return np.vstack(out).astype(np.float32) if out else np.zeros((0, 384), np.float32)


def passage_text(title: str | None, text: str | None) -> str:
    return f"{title or ''}. {text or ''}".strip(". ")


def _load_index(language: str):
    if language not in _index:
        e, i = EMB_DIR / f"emb_{language}.npy", EMB_DIR / f"emb_{language}_ids.npy"
        if not (e.exists() and i.exists()):
            return None
        _index[language] = (np.load(e).astype(np.float32), np.load(i))
    return _index[language]


_stale_warned: set[str] = set()


def semantic_hits(query: str, language: str = "ru", k: int = 50, con=None) -> list[tuple[int, float]]:
    """[(id фрагмента, сходство)] по смыслу, лучшие первыми; пусто, если модели или векторов нет
    или векторы отстали от базы (тогда нужно запустить scripts/build_embeddings.py)."""
    if not available():
        return []
    lang = "uz" if language.startswith("uz") else "ru"
    idx = _load_index(lang)
    if idx is None:
        return []
    if con is not None:
        n = con.execute("SELECT count(*) FROM fragments WHERE language=?", (lang,)).fetchone()[0]
        if n != len(idx[1]):
            if lang not in _stale_warned:
                import sys
                print(f"поиск по смыслу выключен: векторы {lang} отстали от базы, "
                      "запустите scripts/build_embeddings.py", file=sys.stderr)
                _stale_warned.add(lang)
            return []
    mat, ids = idx
    q = _query_vec(query)
    sims = mat @ q
    top = np.argpartition(-sims, min(k, len(sims) - 1))[:k]
    top = top[np.argsort(-sims[top])]
    return [(int(ids[j]), float(sims[j])) for j in top]


_qcache: dict[str, np.ndarray] = {}


def _query_vec(query: str) -> np.ndarray:
    if query not in _qcache:
        if len(_qcache) > 256:
            _qcache.clear()
        _qcache[query] = embed([query], "query")[0]
    return _qcache[query]

