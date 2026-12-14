# Резервные копии

Скрипт `scripts/backup.py` по `config/backup.yaml` упаковывает в zip-архив папки `knowledge/` (с базой законов),
`learning/`, `data/`, `agents/`, `config/`, `work/`, `outbox/`, `docs/`, `.claude/`.
**`.env` с секретами в архив не попадает никогда** (проверяется и при создании, и при проверке архива).

- Куда: `backups/` в рабочей папке, хранятся 7 последних архивов (старые удаляются сами).
- После записи архив проверяется: целость zip, список файлов и sha256 по `manifest.json` внутри архива.
- База SQLite копируется целостно, даже если в этот момент открыта.
- Если свежая копия моложе 20 часов, новая не создаётся: задачу можно запускать часто.
- Файл `PAUSE` в корне останавливает копирование (кроме `--force`).
- Журнал: `logs/actions.log`, вывод планировщика: `logs/backup_task.log`.

**Важно:** сейчас копии лежат только на этом компьютере. Если диск сломается, пропадут и данные, и копии.
Внешний диск или папка облачного диска добавляется одной строкой в `config/backup.yaml`:
```
  - {name: usb, path: "E:/AgentBackups", keep: 14}
```
Если диск не подключён, этот пункт пропускается, остальные копии делаются.

## Команды
```
.venv\Scripts\python.exe -X utf8 scripts\backup.py            # сделать копию
.venv\Scripts\python.exe -X utf8 scripts\backup.py --list     # какие копии есть
.venv\Scripts\python.exe -X utf8 scripts\backup.py --verify backups\backup-20261214-135835.zip
.venv\Scripts\python.exe -X utf8 scripts\backup.py --restore backups\backup-20261214-135835.zip
```
Восстановление распаковывает архив в новую папку `restore\<имя архива>\`, рабочие файлы не перезаписываются:
нужное переносите сами.

## Автоматический запуск (Планировщик заданий Windows)
Я задачу не создавал: это изменение настроек Windows, его делаете вы. Одна команда в PowerShell
(от своего пользователя, права администратора не нужны): каждый день в 13:00 и через 5 минут после входа
в Windows; если компьютер был выключен, копия делается при первой возможности.
```
$a = New-ScheduledTaskAction -Execute 'cmd.exe' -Argument '/c "D:\Agent - For me\scripts\backup_task.cmd"'; $t1 = New-ScheduledTaskTrigger -Daily -At 13:00; $t2 = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME; $t2.Delay = 'PT5M'; $s = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 1); Register-ScheduledTask -TaskName 'AgentBackup' -Action $a -Trigger $t1,$t2 -Settings $s -Description 'Резервная копия D:\Agent - For me'
```
Проверить: `Get-ScheduledTask -TaskName AgentBackup`. Запустить сразу: `Start-ScheduledTask -TaskName AgentBackup`.
Удалить: `Unregister-ScheduledTask -TaskName AgentBackup -Confirm:$false`.
