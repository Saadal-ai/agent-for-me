# Проверка законов на lex.uz (раз в неделю)

`scripts/check_updates.py` скачивает страницы всех актов из `agents/legal/sources.yaml` (пауза 2,5 с между запросами), разбирает их тем же кодом, что и загрузка, и сравнивает с базой по тексту частей. Модель не нужна.

Что в отчёте (`reports/updates/ГГГГ-ММ-ДД.md`, коротко в Telegram с `--notify`):
- какие статьи изменились, появились или исчезли;
- новые даты будущих редакций на lex.uz;
- записи `knowledge/reference/pending_changes.yaml`, которые lex.uz уже внёс в текст (после перезагрузки акта запись удаляется).

Сама проверка базу не меняет. Перезагрузить изменившиеся акты: `--apply`, затем `python -m pytest -q` и эталоны.

## Расписание (по вашему слову)
Понедельник 09:00 по Ташкенту, если компьютер включён (`config/schedule.yaml`, `law_check`). Команда в PowerShell из папки проекта:
```
schtasks /Create /TN "Agent lex.uz check" /SC WEEKLY /D MON /ST 09:00 /TR "\"D:\Agent - For me\scripts\check_updates_task.cmd\""
```
Файл `PAUSE` в корне останавливает и эту проверку.

## Из Telegram

`/laws` запускает ту же проверку без `--apply`, `/laws last` показывает итог последней (docs/TELEGRAM.md).
