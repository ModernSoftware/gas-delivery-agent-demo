// Test-only mount; not packaged in the image or exposed as an MCP capability.
import assert from 'node:assert/strict';
import { readFileSync, writeFileSync } from 'node:fs';
import { randomUUID } from 'node:crypto';
import { execFileSync } from 'node:child_process';
const secrets = JSON.parse(readFileSync('/run/gas/secrets.json', 'utf8'));
Object.assign(process.env, { APP_ENV: 'aws-demo', GAS_IDENTITY_MODE: 'jwt',
  DATABASE_URL: `postgresql://demo:${secrets.databasePassword}@db:5432/gas_delivery_demo`,
  CHECKOUT_SECRET: secrets.checkoutSecret, CHECKOUT_PYTHON: '/opt/venv/bin/python' });
const { default: pg } = await import('/app/export/pack/node_modules/pg/lib/index.js');
const { createWorker } = await import('/app/export/pack/handlers.mjs');
const { confirmationToken } = await import('/app/export/pack/services/checkout-auth.mjs');
const pool = new pg.Pool({ connectionString: process.env.DATABASE_URL });
const worker = createWorker({ log() {} });
const call = subject => ({ principal: { issuer: 'urn:test:cloud', subject, clientId: 'smoke' },
  signal: { throwIfAborted() {} } });
try {
  for (const [subject, customer] of [['ana', 'customer-a'], ['comercio', 'customer-b']])
    await pool.query(`INSERT INTO gas_demo.customer_identities(issuer,subject,client_id,customer_id)
      VALUES ('urn:test:cloud',$1,'smoke',$2) ON CONFLICT DO NOTHING`, [subject, customer]);
  assert.equal((await worker.tools.get_my_profile({}, call('ana'))).isError, undefined);
  assert.equal((await worker.tools.get_order({ order_id: 'ORD-DEMO-0025' }, call('comercio'))).structuredContent.code, 'ORDER_NOT_FOUND');
  const q = (await worker.tools.quote_order({ address_id: 'address-a', items: [{ sku: 'EX-ACERO-13', quantity: 1 }] }, call('ana'))).structuredContent.quote;
  assert.equal(q.totalMinor, 110000);
  const key = randomUUID();
  const args = { quote_id: q.id, idempotency_key: key,
    confirmation_token: confirmationToken(secrets.checkoutSecret, 'customer-a', q.id, q.digest, key) };
  const first = await worker.tools.create_order(args, call('ana'));
  assert.equal(first.isError, undefined);
  const repeated = await worker.tools.create_order(args, call('ana'));
  assert.deepEqual(repeated.structuredContent.order, first.structuredContent.order);
  assert.equal(repeated.structuredContent.replayed, true);
  assert.equal((await pool.query('SELECT count(*)::int AS n FROM gas_demo.order_requests WHERE idempotency_key=$1', [key])).rows[0].n, 1);
  // Direct Python worker call verifies its image dependencies and private DB configuration.
  execFileSync('/opt/venv/bin/python', ['-c', `
import sys
from types import SimpleNamespace
sys.path.insert(0, '/app/export/pack')
import coverage
w=coverage.create_worker(None)
principal={'issuer':'urn:test:cloud','subject':'ana','clientId':'smoke'}
call=SimpleNamespace(principal=principal,signal=SimpleNamespace(throw_if_aborted=lambda:None))
assert w['tools']['check_serviceability']({'address_id':'address-a'},call)['structuredContent']['serviceable']
assert w['tools']['check_serviceability']({'address_id':'address-b'},call)['structuredContent']['code']=='ADDRESS_NOT_FOUND'
`], { stdio: 'inherit' });
  execFileSync('/opt/venv/bin/python', ['/app/export/pack/services/dispatch.py', 'step'], { stdio: 'inherit' });
  const rows = (await pool.query(`SELECT o.id,o.status FROM gas_demo.orders o
    JOIN gas_demo.order_requests r ON r.order_id=o.id WHERE r.idempotency_key=$1`, [key])).rows;
  assert.equal(rows[0].status, 'assigned');
  console.log('PASS: exported image, Node/Python, ownership, persisted checkout, idempotency and dispatch.');
} finally { await worker.close(); await pool.end(); }
