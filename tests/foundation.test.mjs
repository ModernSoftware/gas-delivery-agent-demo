import test from 'node:test';
import assert from 'node:assert/strict';
import { buildDataset, validateDataset, fingerprint } from '../scripts/lib/scenario.mjs';
import { literal, seedSql } from '../scripts/lib/sql.mjs';
import { localConfig } from '../scripts/lib/local-config.mjs';

const local = { APP_ENV: 'local', DEMO_CUSTOMER_ID: 'customer-a', DB_PORT: '54329', DATABASE_URL: 'postgresql://demo:demo_local_only@127.0.0.1:54329/gas_delivery_demo' };

test('history is deterministic with the agreed ownership, status and monetary facts', () => {
  const d = buildDataset();
  assert.equal(fingerprint(d), fingerprint(buildDataset()));
  assert.equal(d.customers.length, 5);
  assert.equal(d.orders.length, 25);
  assert.equal(d.orders.filter(o => o.customerId === 'customer-a').length, 7);
  assert.equal(d.orders.filter(o => o.customerId === 'customer-c').length, 0);
  const active = d.orders.find(o => o.id === 'ORD-DEMO-0025');
  assert.equal(active.totalMinor, 110000);
  assert.equal(active.status, 'out_for_delivery');
  assert.equal(d.orders.filter(o => ['assigned','out_for_delivery'].includes(o.status)).length, 2);
  assert.ok(d.items.some(i => i.unitPriceMinor !== d.products.find(p => p.sku === i.sku).priceMinor));
});

test('fixture validator catches wrong ownership and corrupted totals', () => {
  const d = buildDataset();
  d.orders[0].addressId = 'address-b';
  assert.throws(() => validateDataset(d), /ownership/);
  const other = buildDataset(); other.items[0].lineTotalMinor++;
  assert.throws(() => validateDataset(other), /line total/);
});

test('local commands reject deployment mode, remote DBs and malformed identifiers', () => {
  assert.deepEqual(localConfig(local), { customerId: 'customer-a', port: 54329 });
  for (const override of [
    { APP_ENV: 'production' }, { APP_ENV: undefined },
    { DATABASE_URL: local.DATABASE_URL.replace('127.0.0.1','example.com') },
    { DATABASE_URL: local.DATABASE_URL + '?host=example.com' },
    { DATABASE_URL: local.DATABASE_URL.replace('gas_delivery_demo','other') },
    { DEMO_CUSTOMER_ID: "customer-a'; DROP TABLE orders; --" },
    { DB_PORT: '5432' },
  ]) assert.throws(() => localConfig({ ...local, ...override }));
});

test('SQL literal encoding preserves quotes and rejects unsupported values', () => {
  assert.equal(literal("O'Connor"), "'O''Connor'");
  assert.equal(literal(null), 'NULL');
  assert.throws(() => literal(NaN), /Non-finite/);
  assert.throws(() => literal('a\0b'), /NUL/);
  const d = buildDataset(); d.customers[0].name = "D'Ávila $seed$";
  assert.ok(seedSql(d).includes("D''Ávila $seed$"));
});
