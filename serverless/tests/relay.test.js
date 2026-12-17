// Офлайн-тесты логики облака (без sdk и сети): npm test
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { ask, answers, relay, parseAsk, RelayError, MAX_PENDING, KEEP_SECONDS } from '../tgcloud/lib/relay.js';

class Mem {
  constructor() { this.rows = []; this.allowed = []; this.n = 0; }
  async getAllowed() { return this.allowed; }
  async setAllowed(ids) { this.allowed = ids; }
  async countPending(u) { return this.rows.filter((r) => r.userId === u && ['queued', 'taken'].includes(r.status)).length; }
  async insert(q) { const id = ++this.n; this.rows.push({ id, status: 'queued', answer: null, createdAt: 0, updatedAt: 0, ...q }); return id; }
  async listByUser(u, l) { return this.rows.filter((r) => r.userId === u).sort((a, b) => b.id - a.id).slice(0, l); }
  async takeQueued(l, now) { const r = this.rows.filter((x) => x.status === 'queued').slice(0, l); r.forEach((x) => { x.status = 'taken'; x.updatedAt = now; }); return r; }
  async update(id, f) { const r = this.rows.find((x) => x.id === id); if (!r) return false; Object.assign(r, f); return true; }
  async requeueTaken(before) { let n = 0; this.rows.forEach((x) => { if (x.status === 'taken' && x.updatedAt < before) { x.status = 'queued'; n++; } }); return n; }
  async deleteOlderThan(before) { this.rows = this.rows.filter((x) => x.status === 'queued' || x.updatedAt >= before); }
}

const code = async (p) => { try { await p; } catch (e) { assert.ok(e instanceof RelayError); return e.code; } return null; };

test('чужой и неразрешённый пользователь не может спросить или читать', async () => {
  const s = new Mem();
  assert.equal(await code(ask(s, undefined, { text: 'вопрос про штраф' })), 'UNAUTHORIZED');
  assert.equal(await code(ask(s, 42, { text: 'вопрос про штраф' })), 'FORBIDDEN');
  await relay(s, { op: 'allow', ids: [42, 'x', -1] }, 0);
  assert.deepEqual(s.allowed, [42]);
  assert.equal(await code(answers(s, 43)), 'FORBIDDEN');
});

test('вопрос нормализуется, команды бота срезаются, лимиты работают', async () => {
  assert.deepEqual(parseAsk({ text: '  //pause\n  меня   остановили ', agent: 'root', lang: 'xx', topic: 'police' }),
    { text: 'pause меня остановили', agent: 'auto', lang: 'ru', topic: 'police' });
  assert.equal(await code(Promise.resolve().then(() => parseAsk({ text: 'abc' }))), 'EMPTY');
  assert.equal(await code(Promise.resolve().then(() => parseAsk({ text: 'x'.repeat(2001) }))), 'TOO_LONG');
  assert.equal(parseAsk({ text: 'вопрос', topic: 'Drop table' }).topic, null);
  const s = new Mem(); s.allowed = [7];
  for (let i = 0; i < MAX_PENDING; i++) await ask(s, 7, { text: 'вопрос номер ' + i });
  assert.equal(await code(ask(s, 7, { text: 'ещё один вопрос' })), 'TOO_MANY');
});

test('полный цикл: вопрос → ПК забирает → ответ виден только автору', async () => {
  const s = new Mem(); s.allowed = [7, 8];
  const { id } = await ask(s, 7, { text: 'Мой телефон 901234567, меня остановили', agent: 'legal', lang: 'ru' });
  await ask(s, 8, { text: 'чужой вопрос про налоги' });
  const pulled = await relay(s, { op: 'pull' }, 100);
  assert.equal(pulled.items.length, 2);
  assert.equal((await relay(s, { op: 'pull' }, 101)).items.length, 0, 'повторно не выдаётся');
  assert.equal((await answers(s, 7)).items[0].answer, null, 'ответа ещё нет');
  await relay(s, { op: 'push', id, ok: true, answer: 'Коротко: ...', question: 'Мой телефон [телефон], меня остановили' }, 200);
  const mine = (await answers(s, 7)).items;
  assert.equal(mine.length, 1);
  assert.equal(mine[0].status, 'answered');
  assert.equal(mine[0].answer, 'Коротко: ...');
  assert.ok(!mine[0].text.includes('901234567'), 'в облаке остаётся обезличенный вопрос');
  assert.ok(!('userId' in mine[0]));
});

test('неудача, возврат зависших и чистка старых', async () => {
  const s = new Mem(); s.allowed = [7];
  const { id } = await ask(s, 7, { text: 'вопрос про отпуск' });
  await ask(s, 7, { text: 'второй вопрос' });
  await relay(s, { op: 'pull' }, 1000);
  await relay(s, { op: 'push', id, ok: false, answer: 'секретная ошибка' }, 1000);
  const items = (await answers(s, 7)).items;
  assert.equal(items.find((x) => x.id === id).status, 'failed');
  assert.equal(items.find((x) => x.id === id).answer, null);
  assert.equal((await relay(s, { op: 'requeue' }, 1000 + 3601)).requeued, 1);
  await relay(s, { op: 'pull' }, 1000 + KEEP_SECONDS + 10);
  assert.ok(!s.rows.some((x) => x.id === id), 'старый неудачный удалён');
  assert.equal(await code(relay(s, { op: 'drop' }, 0)), 'BAD_OP');
});
