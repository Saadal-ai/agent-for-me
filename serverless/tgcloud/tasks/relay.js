import { relay } from '../lib/relay.js';
import { store } from '../lib/store.js';

/**
 * Обмен с ПК владельца. Вызывается только командой `npx tgcloud run tasks/relay '<json>'` с CLI-токеном
 * владельца (src/transport/cloud_relay.py); из приложения недоступно (это не endpoint).
 * Результат печатается одной строкой с меткой RELAY_JSON: формат вывода CLI не документирован.
 */
export default async function (input) {
  const out = await relay(store, input, Math.floor(Date.now() / 1000));
  console.log('RELAY_JSON:' + JSON.stringify(out));
  return out;
}
