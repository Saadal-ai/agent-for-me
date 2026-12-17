# Ответы прямо в мини-приложении: Telegram Serverless

Решение владельца 17.12.2026: «Делаем на Serverless; когда дадут доступ, тогда и заработает, а пока кнопка
показывает „В разработке“». Код готов, включается после доступа.

## Как устроено

```
Мини-приложение (app<id>.tgcloud.ai) ──Serverless.call──▶ облако Telegram: endpoints ask / answers + SQLite
                                                              ▲
ПК владельца ──`npx tgcloud run tasks/relay` (только исходящие)─┘  pull: забрать вопросы, push: положить ответ
```

- `serverless/tgcloud/endpoints/ask.js`, `answers.js`: вызываются только из мини-приложения; личность из проверенного
  Telegram `initData`; пускают только id из списка, который присылает ПК (`relay op=allow`, те же аккаунты, что у бота).
  Не больше 5 вопросов без ответа на человека, вопрос до 2000 символов, команды бота срезаются.
- `serverless/tgcloud/tasks/relay.js`: команды ПК (`allow`, `pull`, `push`, `requeue`). Это не эндпоинт: вызвать его
  можно только CLI-токеном владельца. Ответ печатается строкой `RELAY_JSON:...`.
- Логика без sdk в `serverless/tgcloud/lib/relay.js`, тесты офлайн: `cd serverless && npm test`.
- ПК: `src/transport/cloud_relay.py` и цикл в `scripts/telegram_bot.py` (каждые `cloud_poll_s` секунд). Вопрос из облака
  идёт в ту же очередь через `handle_text` (анонимизация, маршрут, лимиты); ответ уходит в приложение и дублируется
  в личный чат автора. В облако вместе с ответом возвращается обезличенный текст вопроса. Ответы хранятся 30 дней.
- В облаке нет `handlers/`: обновления Telegram по-прежнему получает ПК (long polling). Не запускать
  `tgcloud webhook sync` и не добавлять handlers: бот на ПК перестанет получать сообщения.
- Приложение само понимает, где оно открыто: на `*.tgcloud.ai` кнопка «📲 Ответ прямо здесь» работает,
  на любом другом адресе показывает «🚧 В разработке», а «Отправить агенту» шлёт вопрос в чат как раньше.

## Что сделать, когда дадут доступ (по шагам)

1. @BotFather → ваш бот → Serverless → включить; там же CLI Access → скопировать токен вида `app<id>:<секрет>`.
2. На ПК записать токен в .env, не показывая его на экране:
   `echo <токен> | .venv\Scripts\python.exe -X utf8 scripts\env_set.py TGCLOUD_TOKEN`
3. Установить Node.js LTS с nodejs.org (это установка программы: делает владелец), затем в папке проекта:
   `cd serverless`, `npm install` (ставит только @tgcloud/cli из npm), `npm test`.
4. Опубликовать: `npm run build` (копирует webapp в public), затем `npx tgcloud push`. В ответе будет адрес
   `https://app<id>.tgcloud.ai/`.
5. `config/telegram.yaml`: `webapp_url: "https://app<id>.tgcloud.ai/"`, `cloud_relay: true`. Перезапустить бота, /app.

После изменений в `webapp/` повторять `npm run build` и `npx tgcloud push public`.

## Что не проверено (бета, официальную документацию из облачной сессии прочитать не удалось)

Код написан по шаблону SentinelBotsLabs/telegram-serverless-bot и описанию @tgcloud/cli 0.3.0. Проверить на живом
боте: формат вывода `tgcloud run` (ищем метку RELAY_JSON), вызов задачи из `tasks/` через `tgcloud run`, авторизацию
через переменную `TGCLOUD_TOKEN`, что включение Serverless без handlers не ставит вебхук. Если `tgcloud run` для задач
не подходит, запасной путь: сделать relay эндпоинтом с проверкой, что `initData.user.id` = владелец, и вызывать его
из скрытой страницы приложения.
