"""PreToolUse-хук для Bash: грубый фильтр опасных команд. Не полная изоляция (см. docs/SECURITY.md)."""
import json
import re
import sys

cmd = (json.load(sys.stdin).get("tool_input", {}) or {}).get("command", "")
low = cmd.lower()
BLOCK = [
    (r"(^|[\s;&|])(rm\s+-rf|format\s|del\s+/s|rd\s+/s|remove-item\s.*-recurse)", "массовое удаление"),
    (r"\.ssh|appdata|\\users\\(?!public)|/c/users/|keepass|1password|bitwarden|chrome.*user data|mozilla", "путь к личным данным вне папки"),
    (r"(^|[\s;&|])(ssh|scp|nc|ncat|ftp|telnet)\s", "сетевая утилита"),
    # .env, но не .env.example: после «.env» не должно идти буквы, цифры или точки
    (r"(cat|type|get-content|more|less|head|tail|findstr|grep|sls|select-string)\s+[^|;&]*\.env(?![\w.])"
     r"|\$env:|printenv|\benv\b\s*$", "чтение секретов"),
    (r"iex\s|invoke-expression|downloadstring|bitsadmin|certutil\s+-urlcache", "загрузка и запуск кода"),
]
for rx, why in BLOCK:
    if re.search(rx, low):
        print(f"Заблокировано хуком ({why}). Если это нужно, спросите владельца.", file=sys.stderr)
        sys.exit(2)
sys.exit(0)
