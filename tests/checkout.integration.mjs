import assert from 'node:assert/strict';
import test from 'node:test';
import { randomBytes, randomUUID } from 'node:crypto';
import { readFile, writeFile, unlink, readdir } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { StdioClientTransport } from '@modelcontextprotocol/sdk/client/stdio.js';
import { buildDataset } from '../scripts/lib/scenario.mjs';
import { migrationSql, seedSql } from '../scripts/lib/sql.mjs';
import { localConfig } from '../scripts/lib/local-config.mjs';
import { confirmationToken } from '../gas-mcp-server/native/gas-delivery/services/checkout-auth.mjs';
import { createOrderService } from '../gas-mcp-server/native/gas-delivery/services/order-service.mjs';
import { testPool } from './support/checkout-worker.mjs';

test('Workshop 8 through MCP, with independent SQL assertions in an isolated schema', { timeout: 90000 }, async t => {
  localConfig();
  process.env.CHECKOUT_TEST_SCHEMA = `checkout_test_${randomUUID().replaceAll('-', '')}`;
  process.env.CHECKOUT_SECRET = randomBytes(32).toString('hex');
  const db = testPool();
  const read = path => readFile(new URL(`../${path}`, import.meta.url), 'utf8');
  const temporary = new URL(`./support/.mcpack-test-${randomUUID()}.json`, import.meta.url);
  const sessions = [];
  const payload = (address = 'address-a', quantity = 1) => ({ address_id: address, items: [{ sku: 'EX-ACERO-13', quantity }] });
  const approved = (quote, key = randomUUID(), customer = 'customer-a') => ({ quote_id: quote.id, idempotency_key: key,
    confirmation_token: confirmationToken(process.env.CHECKOUT_SECRET, customer, quote.id, quote.digest, key) });
  const call = async (client, name, args, code) => {
    const result = await client.callTool({ name, arguments: args });
    if (code) { assert.equal(result.isError, true); assert.equal(result.structuredContent.code, code); }
    else assert.notEqual(result.isError, true, JSON.stringify(result));
    return result.structuredContent;
  };
  async function session(customer) {
    const client = new Client({ name: 'checkout-test', version: '1.0.0' });
    const transport = new StdioClientTransport({ command: process.execPath,
      args: [fileURLToPath(new URL('./cli.js', import.meta.resolve('@modern-software/mcpack'))), 'serve', fileURLToPath(temporary)],
      env: { ...process.env, DEMO_CUSTOMER_ID: customer }, stderr: 'pipe' });
    transport.stderr?.resume();
    sessions.push({ client, transport });
    await client.connect(transport);
    return client;
  }
  try {
    const migrations = await Promise.all((await readdir(new URL('../db/migrations/', import.meta.url))).sort()
      .map(async name => ({ name, content: await read(`db/migrations/${name}`) })));
    await db.query(migrationSql(migrations));
    await db.query(seedSql(buildDataset()));
    await db.query(await read('db/workshops/02-serviceability.sql'));
    await writeFile(temporary, JSON.stringify({ schemaVersion: 1, name: 'checkout-test', version: '1.0.0',
      workers: { checkout: { runtime: 'node', module: './checkout-worker.mjs', maxConcurrent: 4,
        inheritEnv: ['DATABASE_URL', 'DEMO_CUSTOMER_ID', 'CHECKOUT_TEST_SCHEMA', 'CHECKOUT_SECRET', 'MCP_TEST_PYTHON'] } },
      tools: await Promise.all(['quote_order', 'create_order'].map(async name => ({ name, worker: 'checkout', handler: name,
        description: 'Test binding only', inputSchema: JSON.parse(await read(`docs/workshops/08-checkout/${name}.schema.json`)) })))
    }), { flag: 'wx' });
    const a = await session('customer-a');
    const b = await session('customer-b');
    const quote = async (client = a, args = payload()) => (await call(client, 'quote_order', args)).quote;

    await t.test('server pricing, durable quote and Python coverage boundaries; no stock reservation yet', async () => {
      const q = await quote();
      assert.equal(q.totalMinor, 110000);
      assert.equal(q.subtotalMinor, 95000);
      assert.equal(q.deliveryFeeMinor, 15000);
      assert.equal(q.paymentMode, 'cash_on_delivery');
      assert.equal((await db.query('SELECT snapshot FROM gas_demo.quotes WHERE id=$1', [q.id])).rows[0].snapshot.totalMinor, 110000);
      assert.equal((await db.query("SELECT available FROM gas_demo.inventory WHERE sku='EX-ACERO-13'")).rows[0].available, 12);
      assert.equal((await quote(a, payload('address-a-boundary'))).zone.id, 'zone-a');
      assert.equal((await quote(a, payload('address-a-zone-b'))).deliveryFeeMinor, 20000);
      await call(a, 'quote_order', payload('address-a-outside'), 'OUTSIDE_SERVICE_AREA');
      for (const address of ['address-b', 'missing']) await call(a, 'quote_order', payload(address), 'ADDRESS_NOT_FOUND');
    });
    await t.test('strict schemas and service validation reject supplied identity, price, approval and duplicate SKU', async () => {
      for (const args of [{ ...payload(), customer_id: 'customer-b' }, { ...payload(), totalMinor: 1 }, payload('address-a', 0)])
        await assert.rejects(a.callTool({ name: 'quote_order', arguments: args }), error => error.code === -32602);
      await call(a, 'quote_order', { address_id: 'address-a', items: [...payload().items, ...payload().items] }, 'INVALID_INPUT');
      await call(a, 'quote_order', { address_id: 'address-a', items: [{ sku: 'MISSING', quantity: 1 }] }, 'PRODUCT_UNAVAILABLE');
      const q = await quote();
      await call(a, 'create_order', { ...approved(q), confirmation_token: '0'.repeat(64) }, 'CONFIRMATION_REQUIRED');
      await assert.rejects(a.callTool({ name: 'create_order', arguments: { ...approved(q), confirmed: true } }), error => error.code === -32602);
      await call(b, 'create_order', approved(q), 'QUOTE_NOT_FOUND');
      for (const customer of ['customer-c', 'customer-e']) {
        const other = await session(customer);
        await call(other, 'quote_order', payload(), 'CUSTOMER_UNAVAILABLE');
      }
    });
    await t.test('atomic order, stored prices, event and reservation; lost response retry survives worker restart', async () => {
      const q = await quote();
      const args = approved(q);
      const concurrent = await Promise.all([call(a, 'create_order', args), call(a, 'create_order', args)]);
      assert.equal(concurrent.filter(value => value.replayed).length, 1);
      assert.equal(concurrent[0].order.id, concurrent[1].order.id);
      const first = concurrent.find(value => !value.replayed);
      assert.equal(first.replayed, false);
      const id = first.order.id;
      const row = (await db.query('SELECT * FROM gas_demo.orders WHERE id=$1', [id])).rows[0];
      assert.equal(row.customer_id, 'customer-a'); assert.equal(row.total_minor, q.totalMinor);
      assert.equal(row.payment_status, 'due'); assert.equal(row.status, 'confirmed');
      assert.equal((await db.query('SELECT * FROM gas_demo.order_items WHERE order_id=$1', [id])).rows[0].unit_price_minor, 95000);
      assert.equal((await db.query('SELECT * FROM gas_demo.order_events WHERE order_id=$1', [id])).rows[0].status, 'confirmed');
      assert.equal((await db.query('SELECT * FROM gas_demo.inventory_reservations WHERE order_id=$1', [id])).rows[0].quantity, 1);
      assert.equal((await db.query("SELECT available FROM gas_demo.inventory WHERE sku='EX-ACERO-13'")).rows[0].available, 11);
      const restarted = await session('customer-a');
      await db.query("UPDATE gas_demo.quotes SET created_at=clock_timestamp()-interval '20 minutes', expires_at=clock_timestamp()-interval '1 minute' WHERE id=$1", [q.id]);
      const replay = await call(restarted, 'create_order', args);
      assert.equal(replay.order.id, id); assert.equal(replay.replayed, true);
      assert.equal((await db.query('SELECT count(*)::int AS n FROM gas_demo.order_requests WHERE order_id=$1', [id])).rows[0].n, 1);
      assert.equal((await db.query("SELECT available FROM gas_demo.inventory WHERE sku='EX-ACERO-13'")).rows[0].available, 11);
      await call(a, 'create_order', approved(q), 'QUOTE_ALREADY_USED');
      await call(a, 'create_order', approved(await quote(), args.idempotency_key), 'IDEMPOTENCY_CONFLICT');
    });
    await t.test('expired and changed quotes cannot charge or place an order', async () => {
      const expired = await quote();
      await db.query("UPDATE gas_demo.quotes SET created_at=clock_timestamp()-interval '20 minutes', expires_at=clock_timestamp()-interval '1 minute' WHERE id=$1", [expired.id]);
      await call(a, 'create_order', approved(expired), 'QUOTE_EXPIRED');
      const changed = await quote();
      await db.query("UPDATE gas_demo.products SET price_minor=96000 WHERE sku='EX-ACERO-13'");
      await call(a, 'create_order', approved(changed), 'QUOTE_CHANGED');
      await db.query("UPDATE gas_demo.products SET price_minor=95000 WHERE sku='EX-ACERO-13'");
    });
    await t.test('database failure after inventory update rolls everything back', async () => {
      const q = await quote();
      const stock = (await db.query("SELECT available FROM gas_demo.inventory WHERE sku='EX-ACERO-13'")).rows[0].available;
      await db.query(`CREATE FUNCTION gas_demo.reject_event() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN RAISE EXCEPTION 'test failure'; END $$;
        CREATE TRIGGER checkout_failure BEFORE INSERT ON gas_demo.order_events FOR EACH ROW EXECUTE FUNCTION gas_demo.reject_event();`);
      const service = createOrderService(db, { secret: process.env.CHECKOUT_SECRET, python: process.env.MCP_TEST_PYTHON });
      await assert.rejects(service.createOrder({ customerId: 'customer-a' }, approved(q), { signal: new AbortController().signal }), /test failure/);
      await db.query('DROP TRIGGER checkout_failure ON gas_demo.order_events; DROP FUNCTION gas_demo.reject_event()');
      assert.equal((await db.query('SELECT order_id FROM gas_demo.quotes WHERE id=$1', [q.id])).rows[0].order_id, null);
      assert.equal((await db.query('SELECT count(*)::int AS n FROM gas_demo.orders')).rows[0].n, 26);
      assert.equal((await db.query('SELECT count(*)::int AS n FROM gas_demo.inventory_reservations')).rows[0].n, 1);
      assert.equal((await db.query("SELECT available FROM gas_demo.inventory WHERE sku='EX-ACERO-13'")).rows[0].available, stock);
    });
    await t.test('two concurrent confirmations of the last unit produce one order', async () => {
      await db.query("UPDATE gas_demo.inventory SET available=1 WHERE sku='EX-ACERO-13'");
      const qa = await quote(); const qb = await quote(b, payload('address-b'));
      const results = await Promise.all([
        a.callTool({ name: 'create_order', arguments: approved(qa) }),
        b.callTool({ name: 'create_order', arguments: approved(qb, randomUUID(), 'customer-b') })
      ]);
      assert.equal(results.filter(r => !r.isError).length, 1);
      assert.equal(results.find(r => r.isError).structuredContent.code, 'INSUFFICIENT_STOCK');
      assert.equal((await db.query("SELECT available FROM gas_demo.inventory WHERE sku='EX-ACERO-13'")).rows[0].available, 0);
      assert.equal((await db.query('SELECT count(*)::int AS n FROM gas_demo.orders')).rows[0].n, 27);
    });
    await db.query(await read('db/verify.sql'));
  } finally {
    for (const { client, transport } of sessions) { await client.close(); await transport.close(); }
    await unlink(temporary).catch(() => {});
    await db.query(`DROP SCHEMA ${process.env.CHECKOUT_TEST_SCHEMA} CASCADE`);
    await db.end();
  }
});
