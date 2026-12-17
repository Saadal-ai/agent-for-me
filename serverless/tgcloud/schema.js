import { table, integer, text, index, sql } from 'sdk/db';

/** Вопросы из вкладки «Чат» и ответы агента. Ответ готовит ПК владельца и кладёт сюда через tasks/relay. */
export const questions = table(
  'questions',
  {
    id: integer('id').primaryKey({ autoIncrement: true }),
    userId: integer('user_id').notNull(),
    text: text('text').notNull(),
    agent: text('agent').notNull().default('auto'),
    topic: text('topic'),
    lang: text('lang').notNull().default('ru'),
    status: text('status').notNull().default('queued'), // queued → taken → answered | failed
    answer: text('answer'),
    createdAt: integer('created_at').notNull().default(sql`(unixepoch())`),
    updatedAt: integer('updated_at').notNull().default(sql`(unixepoch())`),
  },
  (t) => ({
    byUser: index('idx_questions_user').on(t.userId, t.id),
    byStatus: index('idx_questions_status').on(t.status, t.id),
  })
);
