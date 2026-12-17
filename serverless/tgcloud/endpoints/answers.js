import { EndpointError } from 'sdk';
import { answers, RelayError } from '../lib/relay.js';
import { store } from '../lib/store.js';

/** Вкладка «Чат»: свои последние вопросы и готовые ответы. */
export default async function (_input, ctx) {
  try {
    return await answers(store, ctx?.initData?.user?.id);
  } catch (e) {
    if (e instanceof RelayError) throw new EndpointError(e.message, { code: e.code });
    throw e;
  }
}
