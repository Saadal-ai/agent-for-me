"""Мост ПК ↔ Telegram Serverless для ответов прямо в мини-приложении (docs/SERVERLESS.md).

ПК сам ходит в облако командой `npx tgcloud run tasks/relay '<json>'` с CLI-токеном владельца
(TGCLOUD_TOKEN в .env): только исходящие запросы, открытых портов нет. Облачные эндпоинты из ПК вызвать нельзя:
их принимает только мини-приложение с проверенным initData. Выключено, пока в config/telegram.yaml cloud_relay: false.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Callable

MARK = "RELAY_JSON:"
PREFIX = {"legal": "/legal ", "finance": "/finance "}


class RelayFailed(RuntimeError):
    pass


def parse_output(out: str) -> dict:
    """Ответ задачи relay: последняя строка с меткой RELAY_JSON (формат вывода CLI не документирован)."""
    for line in reversed((out or "").splitlines()):
        i = line.find(MARK)
        if i >= 0:
            try:
                data = json.loads(line[i + len(MARK):])
            except json.JSONDecodeError:
                break
            if isinstance(data, dict):
                return data
    raise RelayFailed("в выводе tgcloud нет RELAY_JSON")


def npx() -> str | None:
    return shutil.which("npx") or shutil.which("npx.cmd")


def cli_runner(root: Path, token: str, timeout_s: int = 90) -> Callable[[dict], str]:
    """Запуск задачи relay в облаке. Команда строится только из нашего кода, данные идут одним JSON-аргументом."""
    exe = npx()
    if not exe:
        raise RelayFailed("нет npx (Node.js): облачный мост недоступен")
    cwd = root / "serverless"
    env = {**os.environ, "TGCLOUD_TOKEN": token}

    def run(payload: dict) -> str:
        arg = json.dumps(payload, ensure_ascii=False)
        res = subprocess.run([exe, "--no-install", "tgcloud", "run", "tasks/relay", arg], cwd=cwd, env=env,
                             capture_output=True, text=True, encoding="utf-8", timeout=timeout_s)
        if res.returncode != 0:
            # stderr CLI может содержать детали окружения: в журнал только код возврата
            raise RelayFailed(f"tgcloud run: код {res.returncode}")
        return res.stdout
    return run


class CloudRelay:
    def __init__(self, run: Callable[[dict], str]):
        self._run = run

    def call(self, payload: dict) -> dict:
        return parse_output(self._run(payload))

    def allow(self, ids) -> int:
        return int(self.call({"op": "allow", "ids": sorted(int(x) for x in ids)}).get("allowed", 0))

    def pull(self) -> list[dict]:
        items = self.call({"op": "pull"}).get("items") or []
        return [x for x in items if isinstance(x, dict) and isinstance(x.get("id"), int)
                and isinstance(x.get("userId"), int) and isinstance(x.get("text"), str)]

    def push(self, cloud_id: int, ok: bool, answer: str, question: str | None = None) -> bool:
        payload = {"op": "push", "id": int(cloud_id), "ok": bool(ok), "answer": answer or ""}
        if question:
            payload["question"] = question
        return bool(self.call(payload).get("updated"))

    def requeue(self) -> int:
        return int(self.call({"op": "requeue"}).get("requeued", 0))


def question_text(item: dict) -> str:
    """Вопрос из облака → текст для handle_text (та же очередь, анонимизация и маршрут, что у Telegram)."""
    text = " ".join(str(item.get("text", "")).split()).lstrip("/")
    return PREFIX.get(item.get("agent"), "") + text


def intake(relay: CloudRelay, items: list[dict], enqueue: Callable[[str, dict, int], str]) -> int:
    """Вопросы из облака → локальная очередь. enqueue(текст, extra, chat_id) возвращает ответ handle_text;
    chat_id = id автора (личный чат с ботом), ответ дублируется и туда, другим аккаунтам не уходит.
    Если вопрос не принят (вне области, пауза не мешает приёму), этот ответ сразу уходит в приложение."""
    taken = 0
    for item in items:
        reply = enqueue(question_text(item), {"cloud_id": item["id"], "source": "miniapp"}, item["userId"])
        if reply.startswith("Принял вопрос"):
            taken += 1
        else:
            relay.push(item["id"], True, reply)
    return taken
