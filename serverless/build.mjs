// Копирует ../webapp в public/ перед `tgcloud push` (static.source). Без зависимостей.
import { cpSync, rmSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
const here = dirname(fileURLToPath(import.meta.url));
rmSync(join(here, 'public'), { recursive: true, force: true });
cpSync(join(here, '..', 'webapp'), join(here, 'public'), { recursive: true });
console.log('webapp -> public: ok');
