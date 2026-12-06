// Disposable test copy of the authored pack. Never included in a Forge export.
import { randomUUID } from 'node:crypto';
import { existsSync } from 'node:fs';
import { mkdir, readFile, readdir, rm, writeFile } from 'node:fs/promises';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import { localConfig } from '../../scripts/lib/local-config.mjs';
import { buildDataset } from '../../scripts/lib/scenario.mjs';
import { migrationSql, seedSql } from '../../scripts/lib/sql.mjs';

const root = new URL('../../', import.meta.url);
const source = new URL('gas-mcp-server/native/gas-delivery/', root);
const read = path => readFile(new URL(path, root), 'utf8');

export async function createIsolatedPack(python) {
  localConfig();

  if (!python || !existsSync(python))
    throw new Error('Install the native Python requirements before running MCP tests.');

  const schema = `mcp_test_${randomUUID().replaceAll('-', '')}`;
  const temporary = new URL(`.mcpack-test-${randomUUID()}/`, source);
  const require = createRequire(new URL('package.json', source));
  const { Pool } = require('pg');
  const pool = new Pool({ connectionString: process.env.DATABASE_URL, max: 1,
    connectionTimeoutMillis: 3000, statement_timeout: 10000 });
  pool.on('error', () => {});
  const query = (sql, values) => pool.query(sql.replaceAll('gas_demo', schema), values);

  async function close() {
    try {
      // A failed setup statement may have left the sole connection in a transaction.
      await pool.query('ROLLBACK');
      await pool.query(`DROP SCHEMA IF EXISTS ${schema} CASCADE`);
    } finally {
      try {
        await pool.end();
      } finally {
        await rm(temporary, { recursive: true, force: true });
      }
    }
  }

  try {
    const migrations = await Promise.all((await readdir(new URL('db/migrations/', root))).sort()
      .map(async name => ({ name, content: await read(`db/migrations/${name}`) })));
    await query(migrationSql(migrations));
    await query(seedSql(buildDataset()));
    await query(await read('db/workshops/02-serviceability.sql'));
    await mkdir(new URL('services/', temporary), { recursive: true });

    const files = ['handlers.mjs', 'coverage.py', 'guidance.mjs',
      ...(await readdir(new URL('services/', source))).filter(name => /\.(mjs|py)$/.test(name))
        .map(name => `services/${name}`)];

    for (const file of files) {
      const content = await readFile(new URL(file, source), 'utf8');
      await writeFile(new URL(file, temporary), content.replaceAll('gas_demo', schema));
    }

    // Preserve Diego's tools, schemas and bindings; vary only SQL namespace/interpreter.
    const manifest = JSON.parse(await readFile(new URL('mcpack.json', source), 'utf8'));

    for (const worker of Object.values(manifest.workers)) {
      if (worker.runtime === 'python')
        worker.executable = python;
    }

    const manifestUrl = new URL('mcpack.json', temporary);
    await writeFile(manifestUrl, JSON.stringify(manifest), { flag: 'wx', mode: 0o600 });
    return { manifestPath: fileURLToPath(manifestUrl), query, schema, close };
  } catch (error) {
    await close();
    throw error;
  }
}
