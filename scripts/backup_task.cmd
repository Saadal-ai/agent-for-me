@echo off
rem Запуск резервного копирования из Планировщика заданий Windows (docs/BACKUP.md).
cd /d "%~dp0.."
".venv\Scripts\python.exe" -X utf8 scripts\backup.py >> logs\backup_task.log 2>&1
