// An operator command, intentionally absent from the MCP manifest.
import { readFileSync } from 'node:fs';
import pg from 'pg';
import { databaseUrl } from './services/runtime.mjs';

let pool;
let failure = 'BIND_ARGUMENTS_INVALID';
try {
  const [command, subject, customer] = process.argv.slice(2);
  if (process.argv.length !== 5 || command !== 'bind'
      || !/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/.test(subject)
      || !['customer-a', 'customer-b'].includes(customer))
    throw new Error('Invalid operator arguments');
  failure = 'BIND_CONFIGURATION_INVALID';
  const config = JSON.parse(readFileSync('/run/gas/jwt.json', 'utf8'));
  if (config.clientIds.length !== 1) throw new Error('This workshop uses one browser client');
  failure = 'BIND_DATABASE_FAILED';
  pool = new pg.Pool({ connectionString: databaseUrl(), max: 1, connectionTimeoutMillis: 3000, statement_timeout: 5000 });
  pool.on('error', () => {});
  const result = await pool.query(`INSERT INTO gas_demo.customer_identities AS existing (issuer,subject,client_id,customer_id)
    VALUES ($1,$2,$3,$4) ON CONFLICT (issuer,subject) DO UPDATE SET enabled=true
    WHERE existing.customer_id=EXCLUDED.customer_id
      AND existing.client_id IS NOT DISTINCT FROM EXCLUDED.client_id RETURNING existing.customer_id`,
    [config.issuer, subject, config.clientIds[0], customer]);
  failure = 'BINDING_CONFLICT';
  if (result.rowCount !== 1) throw new Error('Existing binding differs');
  console.log('Vínculo de usuario preparado. No se crearon credenciales.');
} catch {
  console.error(`[${failure}] No se creó el vínculo. Usa el sub UUID real, revisa el cliente y evita reasignar un vínculo existente.`);
  process.exitCode = 1;
} finally { await pool?.end(); }
