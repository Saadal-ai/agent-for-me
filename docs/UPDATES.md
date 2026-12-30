# Проверка законов на lex.uz (раз в неделю)

`scripts/check_updates.py` скачивает страницы всех актов из `agents/legal/sources.yaml` (пауза 2,5 с между запросами), разбирает их тем же кодом, что и загрузка, и сравнивает с базой по тексту частей. Модель не нужна.

Что в отчёте (`reports/updates/ГГГГ-ММ-ДД.md`, коротко в Telegram с `--notify`):
- какие статьи изменились, появились или исчезли;
- новые даты будущих редакций на lex.uz;
- готовые ответы и приёмы со ссылкой на часть, текст которой изменился или сдвинулся (с 30.12.2026);
- записи `knowledge/reference/pending_changes.yaml`, которые lex.uz уже внёс в текст (после перезагрузки акта запись удаляется).

Сама проверка базу не меняет. Перезагрузить изменившиеся акты: `--apply` (с 30.12.2026 обновляет и страницы в `data/raw`, и будущие редакции, раньше их текст при этом терялся), затем `python -m pytest -q` и эталоны.

## Расписание (владелец разрешил 17.12.2026)
Понедельник 09:00 по Ташкенту (`config/schedule.yaml`, `law_check`). Если компьютер был выключен, задача запустится, как только он включится (StartWhenAvailable). После проверки законов тот же файл перепроверяет живые ответы (`scripts/live_quality.py`, отчёт `reports/live_quality.md`). Регистрация в PowerShell:
```
$a = New-ScheduledTaskAction -Execute "D:\Agent - For me\scripts\check_updates_task.cmd"
$t = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday -At 09:00
$s = New-ScheduledTaskSettingsSet -StartWhenAvailable
Register-ScheduledTask -TaskName "Agent lex.uz check" -Action $a -Trigger $t -Settings $s
```
Проверить: `Get-ScheduledTask -TaskName "Agent lex.uz check"`. Снять: `Unregister-ScheduledTask -TaskName "Agent lex.uz check"`.
Файл `PAUSE` в корне останавливает и эту проверку.

## Из Telegram

`/laws` запускает ту же проверку без `--apply`, `/laws last` показывает итог последней (docs/TELEGRAM.md).
