import { readdirSync, readFileSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { join } from 'node:path';
import { buildDataset } from './lib/scenario.mjs';

const root = fileURLToPath(new URL('../', import.meta.url));

function files(dir) {
  return readdirSync(dir, { withFileTypes: true }).flatMap(e =>
    ['.git','node_modules','.venv','.cloud','.terraform'].includes(e.name) ? [] : e.isDirectory() ? files(join(dir,e.name)) : [join(dir,e.name)]);
}

for (const file of files(root)) {
  if (file.endsWith('.json')) JSON.parse(readFileSync(file,'utf8'));
  if (file.endsWith('.mjs') || file.endsWith('.js')) {
    const r = spawnSync(process.execPath,['--check',file],{ stdio:'inherit' });
    if (r.status !== 0) process.exit(r.status ?? 1);
  }
}

const d = buildDataset();

console.log(`Syntax and fixture checks passed: ${d.customers.length} customers, ${d.orders.length} orders.`);
