// Local operator command; never an MCP capability or model tool.
import { parseArgs } from 'node:util';
import { createRequire } from 'node:module';
import { localConfig } from './lib/local-config.mjs';

let pool;
try {
  localConfig();
  const { values } = parseArgs({ options: {
    issuer: { type: 'string' }, subject: { type: 'string' }, 'client-id': { type: 'string' },
    customer: { type: 'string' }, disable: { type: 'boolean', default: false }
  } });
  if (!['issuer', 'subject'].every(key => typeof values[key] === 'string'
      && values[key].length > 0 && values[key].length <= 512 && !/[\x00-\x1f]/.test(values[key]))
      || !/^customer-[a-e]$/.test(values.customer ?? '')
      || (values['client-id'] !== undefined && (!values['client-id'] || values['client-id'].length > 256 || /[\x00-\x20\x7f]/.test(values['client-id']))))
    throw new Error('Invalid mapping');
  const require = createRequire(new URL('../gas-mcp-server/native/gas-delivery/package.json', import.meta.url));
  const { Pool } = require('pg');
  pool = new Pool({ connectionString: process.env.DATABASE_URL, max: 1, connectionTimeoutMillis: 3000, statement_timeout: 5000 });
  pool.on('error', () => {});
  const { rowCount } = await pool.query(`
    INSERT INTO gas_demo.customer_identities (issuer, subject, client_id, customer_id, enabled)
    VALUES ($1,$2,$3,$4,$5)
    ON CONFLICT (issuer, subject) DO UPDATE SET enabled=EXCLUDED.enabled
    WHERE customer_identities.customer_id=EXCLUDED.customer_id
      AND customer_identities.client_id IS NOT DISTINCT FROM EXCLUDED.client_id
    RETURNING customer_id
  `, [values.issuer, values.subject, values['client-id'] ?? null, values.customer, !values.disable]);
  if (rowCount !== 1) throw new Error('Existing mapping differs');
  console.log(values.disable ? 'Vínculo de identidad deshabilitado.' : 'Vínculo de identidad preparado. No se crearon credenciales.');
} catch {
  console.error('No se pudo vincular la identidad. Revisa la migración 004 y los parámetros issuer, subject, client-id y customer. No se reasigna un vínculo existente a otro cliente.');
  process.exitCode = 1;
} finally {
  await pool?.end();
}
