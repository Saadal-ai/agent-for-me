// Чистая логика без sdk: проверка входа, правила очереди, команды ПК. Тесты: tests/relay.test.js.
export const MAX_TEXT = 2000;
export const MAX_ANSWER = 30000;
export const MAX_PENDING = 5;          // не больше 5 неотвеченных вопросов на человека
export const KEEP_SECONDS = 30 * 86400; // ответы хранятся 30 дней
export const AGENTS = ['auto', 'legal', 'finance'];
export const LANGS = ['ru', 'uz'];

export class RelayError extends Error {
  constructor(message, code) { super(message); this.code = code; }
}

/** Разрешён ли пользователь: список id приходит с ПК владельца (tasks/relay op=allow). */
export function checkUser(userId, allowedIds) {
  if (!Number.isSafeInteger(userId) || userId <= 0) throw new RelayError('Откройте приложение в Telegram.', 'UNAUTHORIZED');
  if (!Array.isArray(allowedIds) || !allowedIds.includes(userId)) throw new RelayError('Нет доступа.', 'FORBIDDEN');
  return userId;
}

/** Вопрос из приложения: только известные поля, текст одной строкой, без команд бота. */
export function parseAsk(input) {
  const raw = typeof input?.text === 'string' ? input.text : '';
  let text = raw.split(/\s+/).filter(Boolean).join(' ');
  while (text.startsWith('/')) text = text.slice(1);
  if (text.length < 5) throw new RelayError('Напишите вопрос чуть подробнее.', 'EMPTY');
  if (text.length > MAX_TEXT) throw new RelayError(`Вопрос длиннее ${MAX_TEXT} символов.`, 'TOO_LONG');
  const agent = AGENTS.includes(input?.agent) ? input.agent : 'auto';
  const lang = LANGS.includes(input?.lang) ? input.lang : 'ru';
  const topic = typeof input?.topic === 'string' && /^[a-z]{1,20}$/.test(input.topic) ? input.topic : null;
  return { text, agent, lang, topic };
}

/** Публичный вид вопроса для приложения: только свои вопросы, без служебных полей. */
export function publicView(q) {
  return { id: q.id, text: q.text, status: q.status, answer: q.status === 'answered' ? q.answer : null,
    createdAt: q.createdAt, updatedAt: q.updatedAt };
}

/** Вопрос из приложения → запись. store: интерфейс из lib/store.js (в тестах в памяти). */
export async function ask(store, userId, input) {
  checkUser(userId, await store.getAllowed());
  const q = parseAsk(input);
  if ((await store.countPending(userId)) >= MAX_PENDING) {
    throw new RelayError('Уже ждут ответа 5 вопросов. Дождитесь ответов.', 'TOO_MANY');
  }
  const id = await store.insert({ userId, ...q });
  return { id };
}

export async function answers(store, userId) {
  checkUser(userId, await store.getAllowed());
  return { items: (await store.listByUser(userId, 20)).map(publicView) };
}

/** Команды ПК владельца (только через `tgcloud run tasks/relay`, токен CLI есть только у владельца). */
export async function relay(store, input, now) {
  const op = input?.op;
  if (op === 'allow') {
    const ids = Array.isArray(input.ids) ? input.ids.filter((x) => Number.isSafeInteger(x) && x > 0) : [];
    await store.setAllowed(ids);
    return { op, allowed: ids.length };
  }
  if (op === 'pull') {
    await store.deleteOlderThan(now - KEEP_SECONDS);
    const items = await store.takeQueued(10, now);
    return { op, items: items.map((q) => ({ id: q.id, userId: q.userId, text: q.text, agent: q.agent, topic: q.topic, lang: q.lang })) };
  }
  if (op === 'push') {
    if (!Number.isSafeInteger(input.id)) throw new RelayError('нет id', 'BAD_ID');
    const ok = input.ok === true;
    const answer = typeof input.answer === 'string' ? input.answer.slice(0, MAX_ANSWER) : '';
    const fields = { status: ok ? 'answered' : 'failed', answer: ok ? answer : null, updatedAt: now };
    // вопрос в облаке заменяем обезличенным текстом из очереди ПК (персональные данные не храним)
    if (typeof input.question === 'string' && input.question.trim()) fields.text = input.question.slice(0, MAX_TEXT);
    const updated = await store.update(input.id, fields);
    return { op, id: input.id, updated };
  }
  if (op === 'requeue') {
    // ПК взял вопросы, но не успел (выключили): вернуть «taken» старше 1 часа в очередь
    return { op, requeued: await store.requeueTaken(now - 3600) };
  }
  throw new RelayError('неизвестная команда', 'BAD_OP');
}
