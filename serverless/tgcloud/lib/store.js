// Хранилище на sdk/db и sdk/kv. Тот же интерфейс, что у InMemoryStore в tests/relay.test.js.
import { db, kv } from 'sdk';
import { and, desc, asc, eq, inArray, lt, ne } from 'sdk/db';
import { questions } from '../schema.js';

const ALLOWED_KEY = 'relay:allowed_ids';

export const store = {
  async getAllowed() { return (await kv.get(ALLOWED_KEY)) || []; },
  async setAllowed(ids) { await kv.set(ALLOWED_KEY, ids); },
  async countPending(userId) {
    return db.$count(questions, and(eq(questions.userId, userId), inArray(questions.status, ['queued', 'taken'])));
  },
  async insert(q) {
    const [row] = await db.insert(questions).values(q).returning({ id: questions.id }).run();
    return row.id;
  },
  async listByUser(userId, limit) {
    return db.select().from(questions).where(eq(questions.userId, userId)).orderBy(desc(questions.id)).limit(limit).all();
  },
  async takeQueued(limit, now) {
    const rows = await db.select().from(questions).where(eq(questions.status, 'queued')).orderBy(asc(questions.id)).limit(limit).all();
    if (!rows.length) return [];
    // ровно-один раз: помечаем только те, что всё ещё queued
    const taken = await db.update(questions).set({ status: 'taken', updatedAt: now })
      .where(and(inArray(questions.id, rows.map((r) => r.id)), eq(questions.status, 'queued'))).returning({ id: questions.id }).run();
    const ids = new Set(taken.map((r) => r.id));
    return rows.filter((r) => ids.has(r.id));
  },
  async update(id, fields) {
    const rows = await db.update(questions).set(fields).where(eq(questions.id, id)).returning({ id: questions.id }).run();
    return rows.length > 0;
  },
  async requeueTaken(before) {
    const rows = await db.update(questions).set({ status: 'queued' })
      .where(and(eq(questions.status, 'taken'), lt(questions.updatedAt, before))).returning({ id: questions.id }).run();
    return rows.length;
  },
  async deleteOlderThan(before) {
    await db.delete(questions).where(and(ne(questions.status, 'queued'), lt(questions.updatedAt, before))).run();
  },
};
