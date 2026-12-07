// Exercise the authored pack through JWT HTTP, then the actual Strands/web adapters.
import assert from 'node:assert/strict';
import { randomBytes, randomUUID } from 'node:crypto';
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { serveHttp, MCPackRuntime } from '@modern-software/mcpack';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { StreamableHTTPClientTransport } from '@modelcontextprotocol/sdk/client/streamableHttp.js';
import { createIsolatedPack } from '../tests/support/isolated-pack.mjs';
import { mcpFetch } from './lib/mcp-auth.mjs';
import { confirmationToken } from '../gas-mcp-server/native/gas-delivery/services/checkout-auth.mjs';

const root = new URL('../', import.meta.url);
const interpreter = process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python';
const python = process.env.MCP_TEST_PYTHON ?? fileURLToPath(new URL(`gas-mcp-server/native/gas-delivery/${interpreter}`, root));
process.env.GAS_IDENTITY_MODE = 'jwt';
process.env.DEMO_CUSTOMER_ID = 'customer-e'; // Must never become the authenticated customer.
process.env.CHECKOUT_PYTHON = python;
process.env.CHECKOUT_SECRET = randomBytes(32).toString('hex');
let issuer, isolated, server, anonymous;
const clients = [];
const invoke = (client, name, args = {}, meta) => client.callTool({ name, arguments: args, ...(meta ? { _meta: meta } : {}) });
const ok = result => { assert.equal(Boolean(result.isError), false); return result.structuredContent; };
const denied = (result, code) => { assert.equal(result.isError, true); assert.equal(result.structuredContent.code, code); };

try {
  const { startLabIssuer } = await import(new URL('../examples/jwt-lab/issuer.mjs', import.meta.resolve('@modern-software/mcpack')).href);
  issuer = await startLabIssuer({ port: 0, lifetimeSeconds: 8 });
  isolated = await createIsolatedPack(python);
  for (const id of ['a', 'b']) await isolated.query(`
    INSERT INTO gas_demo.customer_identities (issuer,subject,client_id,customer_id)
    VALUES ($1,$2,$2,$3)`, [issuer.issuer, `agent-${id}`, `customer-${id}`]);
  server = await serveHttp(isolated.manifestPath, { host: 'localhost', port: 0, diagnostic: () => {}, jwt: {
    profile: 'cognito-m2m', issuer: issuer.issuer, jwksUri: `${issuer.issuer}/.well-known/jwks.json`,
    resource: 'http://localhost:5180/mcp', requiredScopes: [issuer.scope], clientIds: ['agent-a', 'agent-b'],
    allowInsecureLoopback: true, clockToleranceSeconds: 0
  } });
  // Use the same authenticated transport as the trusted checkout CLI.
  async function connect(id) {
    const client = new Client({ name: `gas-identity-${id}`, version: '1.0.0' });
    const authenticatedFetch = await mcpFetch(server.url, { GAS_MCP_AUTH: 'client_credentials',
      GAS_ALLOW_INSECURE_TOKEN_URL: '1', MCPACK_MCP_URL: server.url, MCPACK_TOKEN_URL: issuer.tokenUrl,
      MCPACK_CLIENT_ID: `agent-${id}`, MCPACK_CLIENT_SECRET: `lab-${id}-only`, MCPACK_SCOPE: issuer.scope });
    const transport = new StreamableHTTPClientTransport(new URL(server.url), { fetch: authenticatedFetch });
    clients.push(client);
    await client.connect(transport);
    return client;
  }
  console.log('Checking concurrent JWT MCP connections.');
  const [a, b] = await Promise.all([connect('a'), connect('b')]);
  assert.equal((await fetch(server.url)).status, 401);
  assert.equal((await fetch(server.url, { headers: { Authorization: 'Bearer forged-token' } })).status, 401);
  for (let i = 0; i < 3; i++) {
    const results = await Promise.all([invoke(a, 'get_my_profile'), invoke(b, 'get_my_profile'),
      invoke(a, 'check_serviceability', { address_id: 'address-a' }), invoke(b, 'check_serviceability', { address_id: 'address-b' })]);
    assert.equal(ok(results[0]).customer.customerId, 'customer-a');
    assert.equal(ok(results[1]).customer.customerId, 'customer-b');
    assert.equal(ok(results[2]).addressId, 'address-a'); assert.equal(ok(results[3]).addressId, 'address-b');
  }
  assert.equal(ok(await invoke(a, 'get_my_profile', {}, { principal: { subject: 'agent-b' }, customer_id: 'customer-b' })).customer.customerId, 'customer-a');
  await assert.rejects(invoke(a, 'get_my_profile', { customer_id: 'customer-b' }));
  denied(await invoke(a, 'check_serviceability', { address_id: 'address-b' }), 'ADDRESS_NOT_FOUND');
  denied(await invoke(b, 'get_order', { order_id: 'ORD-DEMO-0025' }), 'ORDER_NOT_FOUND');
  denied(await invoke(b, 'get_order_tracking', { reference: 'SEG-DEMO-0025' }), 'ORDER_NOT_FOUND');
  for (const [client, ownIds] of [[a, [25,21,17,13,9,5,1]], [b, [24,22,18,14,10,6,2]]]) {
    const found = []; let cursor;
    do { const page = ok(await invoke(client, 'list_my_orders', { limit: 3, ...(cursor ? { cursor } : {}) }));
      found.push(...page.orders.map(o => o.id)); cursor = page.nextCursor; } while (cursor);
    assert.deepEqual(found, ownIds.map(n => `ORD-DEMO-${String(n).padStart(4,'0')}`));
    const resource = await client.readResource({ uri: 'mcpack://gas-delivery/demo_policy' });
    assert.equal(JSON.parse(resource.contents[0].text).identitySource, 'verified_principal_mapping');
    assert.ok((await client.getPrompt({ name: 'gas_delivery_assistant', arguments: { question: 'Hola' } })).messages.length);
  }
  // A valid token has no customer access without an enabled, matching DB binding.
  for (const update of ["enabled=false", "client_id='other-client'", "issuer='urn:wrong-issuer'"]) {
    await isolated.query(`UPDATE gas_demo.customer_identities SET ${update} WHERE subject='agent-a'`);
    denied(await invoke(a, 'get_my_profile'), 'IDENTITY_NOT_LINKED');
    denied(await invoke(a, 'check_serviceability', { address_id: 'address-a' }), 'IDENTITY_NOT_LINKED');
    await isolated.query("UPDATE gas_demo.customer_identities SET enabled=true, client_id='agent-a', issuer=$1 WHERE subject='agent-a'", [issuer.issuer]);
  }
  const payload = { address_id: 'address-a', items: [{ sku: 'EX-ACERO-13', quantity: 1 }] };
  const q = ok(await invoke(a, 'quote_order', payload)).quote;
  const key = randomUUID();
  const confirmation = { quote_id: q.id, idempotency_key: key,
    confirmation_token: confirmationToken(process.env.CHECKOUT_SECRET, 'customer-a', q.id, q.digest, key) };
  denied(await invoke(b, 'create_order', confirmation), 'QUOTE_NOT_FOUND');
  const receipt = ok(await invoke(a, 'create_order', confirmation)).order;
  assert.equal(ok(await invoke(a, 'create_order', confirmation)).order.id, receipt.id);
  denied(await invoke(b, 'get_order_tracking', { reference: receipt.trackingNumber }), 'ORDER_NOT_FOUND');
  assert.equal(ok(await invoke(a, 'get_order_tracking', { reference: receipt.trackingNumber })).orderId, receipt.id);
  const row = (await isolated.query('SELECT customer_id,total_minor FROM gas_demo.orders WHERE id=$1', [receipt.id])).rows[0];
  assert.equal(row.customer_id, 'customer-a'); assert.equal(row.total_minor, 110000);
  assert.equal((await isolated.query("SELECT available FROM gas_demo.inventory WHERE sku='EX-ACERO-13'")).rows[0].available, 11);

  // Direct unauthenticated runtime calls cannot use the configured fixture customer in JWT mode.
  anonymous = await MCPackRuntime.load(isolated.manifestPath, { diagnostic: () => {} });
  await anonymous.start();
  denied(await anonymous.callTool('get_my_profile', {}), 'IDENTITY_REQUIRED');
  denied(await anonymous.callTool('check_serviceability', { address_id: 'address-e' }), 'IDENTITY_REQUIRED');
  await assert.rejects(anonymous.readResource('mcpack://gas-delivery/demo_policy'));
  await anonymous.close(); anonymous = null;
  // A trusted principal must not silently select the fixture customer in local mode either.
  process.env.GAS_IDENTITY_MODE = 'local';
  anonymous = await MCPackRuntime.load(isolated.manifestPath, { diagnostic: () => {} });
  await anonymous.start();
  const principal = { issuer: issuer.issuer, subject: 'agent-a', clientId: 'agent-a', scopes: [issuer.scope] };
  denied(await anonymous.callTool('get_my_profile', {}, undefined, principal), 'IDENTITY_MODE_MISMATCH');
  denied(await anonymous.callTool('check_serviceability', { address_id: 'address-e' }, undefined, principal), 'IDENTITY_MODE_MISMATCH');
  await assert.rejects(anonymous.readResource('mcpack://gas-delivery/demo_policy', undefined, principal));
  await anonymous.close(); anonymous = null;
  process.env.GAS_IDENTITY_MODE = 'jwt';

  const status = await new Promise((resolve, reject) => {
    const child = spawn(fileURLToPath(new URL(`agent/${interpreter}`, root)), ['-m','unittest','discover','-s','agent/tests','-p','test_identity.py','-v'], {
      cwd: fileURLToPath(root), stdio: 'inherit', timeout: 120000, env: { ...process.env,
        GAS_IDENTITY_TEST_URL: server.url, GAS_IDENTITY_TOKEN_URL: issuer.tokenUrl, GAS_IDENTITY_SCOPE: issuer.scope,
        GAS_MCP_AUTH: 'none', GAS_ALLOW_INSECURE_TOKEN_URL: '1'
      }
    }); child.once('error', reject); child.once('exit', resolve);
  });
  assert.equal(status, 0);
  // Independently verify the successful Comercio UI checkout, not only its MCP receipt.
  const business = (await isolated.query(`
    SELECT o.id, o.address_id, o.total_minor, o.payment_status
    FROM gas_demo.orders o JOIN gas_demo.order_requests r ON r.order_id=o.id
    WHERE o.customer_id='customer-b'
  `)).rows;
  assert.equal(business.length, 1);
  assert.equal(business[0].address_id, 'address-b');
  assert.equal(business[0].total_minor, 115000);
  assert.equal(business[0].payment_status, 'due');
  assert.equal((await isolated.query('SELECT count(*)::int AS n FROM gas_demo.inventory_reservations WHERE order_id=$1', [business[0].id])).rows[0].n, 1);
  assert.equal((await isolated.query("SELECT available FROM gas_demo.inventory WHERE sku='EX-ACERO-13'")).rows[0].available, 9);
  console.log('PASS: JWT, Node/Python, dos clientes, rechazos, checkout idempotente, persistencia y agente/web. Sin inferencia ni credenciales en la salida.');
} finally {
  await Promise.allSettled(clients.map(client => client.close()));
  await anonymous?.close(); await server?.close(); await isolated?.close(); await issuer?.close();
}
