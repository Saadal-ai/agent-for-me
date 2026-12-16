import importlib.util
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load():
    spec = importlib.util.spec_from_file_location("doctor", ROOT / "scripts/doctor.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_doctor_reports_missing_env_without_secrets(tmp_path):
    d = _load()
    for rel in ("agents/legal/sources.yaml", "config/telegram.yaml"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, tmp_path / rel)
    res = {what: ok for ok, what, _ in d.check(tmp_path)}
    assert res[".env нет"] is False
    assert res["база законов"] is False
    (tmp_path / ".env").write_text("TELEGRAM_BOT_TOKEN=secret123\nTELEGRAM_ALLOWED_USERNAMES=a\n", "utf-8")
    out = d.check(tmp_path)
    text = " ".join(w + f for _, w, f in out)
    assert "secret123" not in text
    assert any(w == "токен бота задан" and ok for ok, w, _ in out)
    assert any(w == "привязка аккаунтов" and not ok for ok, w, _ in out)
