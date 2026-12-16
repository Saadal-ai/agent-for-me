@echo off
rem Еженедельная проверка lex.uz из Планировщика заданий Windows (docs/UPDATES.md).
cd /d "%~dp0.."
if exist PAUSE exit /b 0
".venv\Scripts\python.exe" -X utf8 scripts\check_updates.py --notify >> logs\check_updates.log 2>&1
