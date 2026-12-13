# Agent - For me

Личная платформа агентов. Первый агент: юридический (Узбекистан, pilot). Правила: `CLAUDE.md`, `PLATFORM.md`, `OPERATIONS.md`, `LEGAL_AGENT_SPEC.md`. Состояние: `docs/STATE.md`.

## Установка на Windows (один раз)

В PowerShell:

```powershell
cd "D:\"
git clone https://github.com/<ваш-логин>/agent-for-me.git "Agent - For me"
cd "D:\Agent - For me"
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -X utf8 scripts\load_lexuz.py
.venv\Scripts\python.exe -X utf8 tests\run_all.py
```

Если папка `D:\Agent - For me` уже есть, клонируйте рядом и перенесите файлы.

## Пользоваться

```powershell
.venv\Scripts\python.exe -X utf8 -m src.cli search "меня остановили и хотят досмотреть"
.venv\Scripts\python.exe -X utf8 -m src.cli article KoAP 289
.venv\Scripts\python.exe -X utf8 -m src.cli article KoAP 289 --lang uz
.venv\Scripts\python.exe -X utf8 -m src.cli check outbox\2026-12-13_dosmotr.ru.md
.venv\Scripts\python.exe -X utf8 -m src.cli brv 15.09.2026 5
```

Задать вопрос агенту: откройте Claude Code в этой папке и спросите обычными словами. Он ответит по скиллу `legal-answer`.

## Обновить после изменений из облачной сессии

```powershell
git pull
```
