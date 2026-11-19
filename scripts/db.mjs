import { spawnSync } from 'node:child_process';
import { readFileSync, readdirSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { buildDataset } from './lib/scenario.mjs';
import { literal, migrationSql, seedSql } from './lib/sql.mjs';
import { localConfig } from './lib/local-config.mjs';

const root = fileURLToPath(new URL('../', import.meta.url));
const read = path => readFileSync(new URL(`../${path}`, import.meta.url), 'utf8');

const migrations = () => readdirSync(new URL('../db/migrations/', import.meta.url)).filter(n => /^\d+.*\.sql$/.test(n)).sort()
  .map(name => ({ name, content: read(`db/migrations/${name}`) }));

function compose(args, input) {
  const result = spawnSync('docker', ['compose', ...args], {
    cwd: root, env: process.env, input, encoding: 'utf8', maxBuffer: 10 * 1024 * 1024,
    stdio: input === undefined ? 'inherit' : ['pipe', 'pipe', 'pipe'],
  });

  if (result.error)
    throw new Error('Docker Compose could not start. Install/start Docker Desktop (Linux containers) or Docker Engine + Compose.');

  if (input !== undefined) {
    if (result.stdout)
      process.stdout.write(result.stdout);

    if (result.stderr)
      process.stderr.write(result.stderr);
  }

  if (result.status !== 0) throw new Error(`Docker Compose failed (${result.status ?? result.signal}). See output above.`);
}

function sql(text) {
  compose(['exec','-T','db','psql','-X','-v','ON_ERROR_STOP=1','-U','demo','-d','gas_delivery_demo'], text);
}

function migrate() { sql(migrationSql(migrations())); }

function seed() { sql(seedSql(buildDataset())); }

try {
  const config = localConfig();
  const command = process.argv[2];

  if (command === 'up')
    compose(['up','-d','--wait','--wait-timeout','90','db']);
  else if (command === 'down')
    compose(['down']);
  else if (command === 'migrate')
    migrate();
  else if (command === 'seed')
    seed();
  else if (command === 'verify')
    sql(read('db/verify.sql'));
  else if (command === 'test')
    sql(read('tests/database.sql'));
  else if (command === 'coverage-fixtures')
    sql(read('db/workshops/02-serviceability.sql'));
  else if (command === 'inspect')
    sql(`SELECT scenario_id, demo_now, locale FROM gas_demo.demo_metadata;
        SELECT customer_number,display_name,status FROM gas_demo.customers WHERE id=${literal(config.customerId)};
        SELECT id,status,total_minor,currency,created_at FROM gas_demo.orders WHERE customer_id=${literal(config.customerId)} ORDER BY created_at DESC,id DESC;`);
  else if (command === 'reset') {
    if (process.argv[3] !== '--confirm=gas-delivery-demo-local' || process.argv.length !== 4) {
      throw new Error('Reset deletes all demo-schema data. Run npm run db:reset -- --confirm=gas-delivery-demo-local only for this disposable lab.');
    }

    sql(`BEGIN;
        SELECT pg_advisory_xact_lock(7171701);
        DO $guard$ BEGIN
          IF NOT EXISTS (SELECT 1 FROM gas_demo.demo_metadata WHERE scenario_id='montevideo-v1' AND synthetic) THEN
            RAISE EXCEPTION 'Refusing reset: expected synthetic scenario marker not found';
          END IF;
        END $guard$;
        DROP SCHEMA gas_demo CASCADE;
        COMMIT;`);
    migrate();
    seed();
    sql(read('db/verify.sql'));
  } else throw new Error('Unknown command. Use an npm db:* command from package.json.');
} catch (error) {
  // Configuration errors deliberately do not include credential-bearing URLs.
  console.error(error.message);
  process.exitCode = 1;
}
