// Test-only mount; not packaged in the image or exposed as an MCP capability.
import assert from 'node:assert/strict';
import { readFileSync, writeFileSync } from 'node:fs';
import { randomUUID } from 'node:crypto';
import { execFileSync, spawnSync } from 'node:child_process';
const secrets = JSON.parse(readFileSync('/run/gas/secrets.json', 'utf8'));
Object.assign(process.env, { APP_ENV: 'aws-demo', GAS_IDENTITY_MODE: 'jwt',
  DATABASE_URL: `postgresql://demo:${secrets.databasePassword}@db:5432/gas_delivery_demo`,
  CHECKOUT_SECRET: secrets.checkoutSecret, CHECKOUT_PYTHON: '/opt/venv/bin/python' });
const { default: pg } = await import('/app/export/pack/node_modules/pg/lib/index.js');
const { createWorker } = await import('/app/export/pack/handlers.mjs');
const { confirmationToken } = await import('/app/export/pack/services/checkout-auth.mjs');
const pool = new pg.Pool({ connectionString: process.env.DATABASE_URL });
const worker = createWorker({ log() {} });
const jwt = JSON.parse(readFileSync('/run/gas/jwt.json', 'utf8'));
const ana = '00000000-0000-7000-8000-000000000001';
const comercio = '00000000-0000-7000-8000-000000000002';
const otherClient = '00000000-0000-7000-8000-000000000003';
const call = subject => ({ principal: { issuer: jwt.issuer, subject, clientId: jwt.clientIds[0] },
  signal: { throwIfAborted() {} } });
const bind = (subject, customer, expectedError) => {
  const result = spawnSync('python3', ['/app/entrypoint.py', 'bind', subject, customer], { encoding: 'utf8' });
  assert.equal(result.status, expectedError ? 1 : 0, result.stderr);
  if (expectedError) assert.ok(result.stderr.includes(`[${expectedError}]`), result.stderr);
  else assert.ok(result.stdout.includes('Vínculo de usuario preparado.'));
};
try {
  assert.equal((await pool.query('SELECT count(*)::int AS n FROM gas_demo.customer_identities')).rows[0].n, 0,
    'Cloud seed must not copy or fabricate provider identity bindings');
  bind(ana, 'customer-a');
  bind(ana, 'customer-a'); // Exact retries succeed without duplicating a mapping.
  bind(comercio, 'customer-b');
  await pool.query('UPDATE gas_demo.customer_identities SET enabled=false WHERE subject=$1', [ana]);
  bind(ana, 'customer-a'); // An identical disabled mapping can be re-enabled.
  bind(ana, 'customer-b', 'BINDING_CONFLICT');
  bind('-'.repeat(36), 'customer-a', 'BIND_ARGUMENTS_INVALID');
  bind('ana', 'customer-a', 'BIND_ARGUMENTS_INVALID');
  bind(ana, 'customer-c', 'BIND_ARGUMENTS_INVALID');
  await pool.query(`INSERT INTO gas_demo.customer_identities(issuer,subject,client_id,customer_id)
    VALUES ($1,$2,'different-browser-client','customer-a')`, [jwt.issuer, otherClient]);
  bind(otherClient, 'customer-a', 'BINDING_CONFLICT');
  const identities = (await pool.query(`SELECT subject,customer_id,client_id,enabled
    FROM gas_demo.customer_identities WHERE issuer=$1 ORDER BY subject`, [jwt.issuer])).rows;
  assert.deepEqual(identities, [
    { subject: ana, customer_id: 'customer-a', client_id: jwt.clientIds[0], enabled: true },
    { subject: comercio, customer_id: 'customer-b', client_id: jwt.clientIds[0], enabled: true },
    { subject: otherClient, customer_id: 'customer-a', client_id: 'different-browser-client', enabled: true }
  ]);
  console.log('PASS: cloud seed has no identities; real binding CLI creates, retries, re-enables and rejects reassignment.');
  assert.equal((await worker.tools.get_my_profile({}, call(ana))).isError, undefined);
  assert.equal((await worker.tools.get_order({ order_id: 'ORD-DEMO-0025' }, call(comercio))).structuredContent.code, 'ORDER_NOT_FOUND');
  const q = (await worker.tools.quote_order({ address_id: 'address-a', items: [{ sku: 'EX-ACERO-13', quantity: 1 }] }, call(ana))).structuredContent.quote;
  assert.equal(q.totalMinor, 110000);
  const key = randomUUID();
  const args = { quote_id: q.id, idempotency_key: key,
    confirmation_token: confirmationToken(secrets.checkoutSecret, 'customer-a', q.id, q.digest, key) };
  const first = await worker.tools.create_order(args, call(ana));
  assert.equal(first.isError, undefined);
  const repeated = await worker.tools.create_order(args, call(ana));
  assert.deepEqual(repeated.structuredContent.order, first.structuredContent.order);
  assert.equal(repeated.structuredContent.replayed, true);
  assert.equal((await pool.query('SELECT count(*)::int AS n FROM gas_demo.order_requests WHERE idempotency_key=$1', [key])).rows[0].n, 1);
  // Direct Python worker call verifies its image dependencies and private DB configuration.
  execFileSync('/opt/venv/bin/python', ['-c', `
import sys, json
from types import SimpleNamespace
sys.path.insert(0, '/app/export/pack')
import coverage
w=coverage.create_worker(None)
jwt=json.load(open('/run/gas/jwt.json'))
principal={'issuer':jwt['issuer'],'subject':'${ana}','clientId':jwt['clientIds'][0]}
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
