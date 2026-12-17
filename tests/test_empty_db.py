"""Пустая база законов (свежий клон, новое облако): CLI падает громко, а не отвечает «ничего не найдено»."""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.core.knowledge import store  # noqa: E402


def test_loaded_acts(tmp_path):
    con = store.connect(tmp_path / "x.sqlite")
    assert store.loaded_acts(con) == set()
    frag = {"code": "KoAP", "act_id": "1", "article": "1", "part": 1, "text": "текст", "language": "ru",
            "status": "active", "source_url": "u", "fetched_at": "2026-12-17", "hash": "h"}
    store.replace_act(con, "KoAP", "ru", [frag], {"act_id": "1"})
    assert store.loaded_acts(con) == {("KoAP", "ru")}


def test_cli_search_fails_on_empty_db(tmp_path):
    env = dict(os.environ, PYTHONPATH=str(ROOT))
    r = subprocess.run([sys.executable, "-X", "utf8", "-m", "src.cli", "search", "штраф"],
                       cwd=tmp_path, env=env, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 3
    assert "load_lexuz.py --missing" in r.stderr


def test_fetch_retries_network_errors(tmp_path, monkeypatch):
    import urllib.error
    from src.core.acquisition import lexuz_fetch as lf
    calls = []

    def fake(url, timeout):
        calls.append(url)
        if len(calls) < 3:
            raise urllib.error.URLError(ConnectionResetError(104, "reset"))
        return b"x" * 60_000, url, 200

    monkeypatch.setattr(lf, "_get", fake)
    monkeypatch.setattr(lf.time, "sleep", lambda s: None)
    path, meta = lf.fetch("https://lex.uz/docs/1", tmp_path, "T_ru")
    assert len(calls) == 3 and path.exists()

    calls.clear()
    monkeypatch.setattr(lf, "_get", lambda u, t: (_ for _ in ()).throw(urllib.error.URLError("down")))
    import pytest
    with pytest.raises(lf.FetchError):
        lf.fetch("https://lex.uz/docs/1", tmp_path, "T_ru")
