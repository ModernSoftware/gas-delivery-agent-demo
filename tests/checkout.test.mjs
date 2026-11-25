import assert from 'node:assert/strict';
import test from 'node:test';
import { checkout, checkoutUrl } from '../scripts/checkout.mjs';
import { confirmationToken } from '../gas-mcp-server/native/gas-delivery/services/checkout-auth.mjs';

const q = { id: 'f4245659-1364-4b15-a3a9-d508c1e7a100', customerId: 'customer-a', digest: 'a'.repeat(64),
  expiresAt: '2026-11-22T18:00:00Z', currency: 'UYU', paymentMode: 'cash_on_delivery',
  address: { id: 'address-a', label: 'Casa A' }, zone: { name: 'Zona A' },
  items: [{ sku: 'EX-ACERO-13', productName: 'Garrafa', quantity: 1, lineTotalMinor: 95000 }],
  subtotalMinor: 95000, deliveryFeeMinor: 15000, totalMinor: 110000 };
const secret = 'b'.repeat(64);
function setup() {
  const calls = [];
  const args = { url: 'http://localhost:5173/mcp', secret, address: 'address-a', items: [{ sku: 'EX-ACERO-13', quantity: 1 }],
    print: () => {}, ask: async () => `CONFIRMAR ${q.id}`, save: async () => 'saved.json',
    client: { async callTool({ name, arguments: input }) {
      calls.push({ name, input });
      const value = name === 'get_my_profile' ? { customer: { customerId: 'customer-a', displayName: 'Ana', customerNumber: 'CLI-DEMO-0001' } }
        : name === 'quote_order' ? { quote: q }
          : { order: { id: 'ORD-DEMO-0026', trackingNumber: 'SEG-DEMO-0026', totalMinor: 110000 }, replayed: false };
      return { structuredContent: value };
    } }
  };
  return { args, calls };
}
test('checkout only signs and places after exact confirmation and successful durable save', async () => {
  for (const answer of ['sí', 'CONFIRMAR', '', `CONFIRMAR ${q.id} extra`]) {
    const { args, calls } = setup(); args.ask = async () => answer;
    args.save = async () => assert.fail('Unconfirmed request must not be saved');
    assert.equal(await checkout(args), null);
    assert.deepEqual(calls.map(c => c.name), ['get_my_profile', 'quote_order']);
  }
  const { args, calls } = setup(); let saved;
  args.save = async record => {
    assert.deepEqual(calls.map(c => c.name), ['get_my_profile', 'quote_order']);
    saved = record; return 'saved.json';
  };
  await checkout(args);
  assert.deepEqual(calls[2].input, saved.args);
  assert.equal(saved.args.confirmation_token, confirmationToken(secret, 'customer-a', q.id, q.digest, saved.args.idempotency_key));
  const failed = setup(); failed.args.save = async () => { throw new Error('Disk full'); };
  await assert.rejects(checkout(failed.args), /Disk full/);
  assert.equal(failed.calls.length, 2);
});
test('retry uses the saved authorization, no new quote/key/confirmation; rejects different customer/server', async () => {
  const { args } = setup(); let record;
  args.save = async value => { record = value; return 'saved.json'; };
  await checkout(args);
  const retry = setup(); retry.args.retry = record;
  retry.args.ask = async () => assert.fail('Do not ask to approve the same request again');
  retry.args.save = async () => assert.fail('Do not generate another request');
  await checkout(retry.args);
  assert.deepEqual(retry.calls.map(c => c.name), ['get_my_profile', 'create_order']);
  assert.deepEqual(retry.calls[1].input, record.args);
  for (const patch of [{ customerId: 'customer-b' }, { url: 'http://localhost:5174/mcp' }]) {
    const changed = setup(); changed.args.retry = { ...record, ...patch };
    await assert.rejects(checkout(changed.args), /no corresponde/);
    assert.equal(changed.calls.length, 1);
  }
});
test('checkout accepts loopback only and confirmation binds customer, quote, contents and retry key', () => {
  for (const host of ['localhost', '127.0.0.1', '[::1]']) assert.ok(checkoutUrl(`http://${host}:5173/mcp`));
  for (const url of ['https://example.com/mcp', 'http://example.com/mcp', 'http://x:y@localhost/mcp', 'http://localhost/mcp?x=1'])
    assert.throws(() => checkoutUrl(url));
  const values = ['customer-a', q.id, q.digest, 'retry-key'];
  const original = confirmationToken(secret, ...values);
  for (let i = 0; i < values.length; i++) {
    const changed = [...values]; changed[i] += 'changed';
    assert.notEqual(confirmationToken(secret, ...changed), original);
  }
});
