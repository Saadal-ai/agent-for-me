import { EndpointError } from 'sdk';
import { ask, RelayError } from '../lib/relay.js';
import { store } from '../lib/store.js';

/** Вкладка «Чат»: принять вопрос. Личность только из проверенного Telegram initData. */
export default async function (input, ctx) {
  try {
    return await ask(store, ctx?.initData?.user?.id, input);
  } catch (e) {
    if (e instanceof RelayError) throw new EndpointError(e.message, { code: e.code });
    throw e;
  }
}
