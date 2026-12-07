// Execute the authored pack in an isolated SQL schema; no live workshop stock is touched.
import { randomBytes, randomUUID } from 'node:crypto';
import { readFile, writeFile, readdir, mkdir, rm } from 'node:fs/promises';
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { serveHttp } from '@modern-software/mcpack';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { StreamableHTTPClientTransport } from '@modelcontextprotocol/sdk/client/streamableHttp.js';
import assert from 'node:assert/strict';
import { localConfig } from './lib/local-config.mjs';
import { migrationSql, seedSql } from './lib/sql.mjs';
import { buildDataset } from './lib/scenario.mjs';
import { testPool } from '../tests/support/checkout-worker.mjs';

localConfig();
// Baseline suites retain the original local-authoring contract.
process.env.GAS_IDENTITY_MODE = 'local';
process.env.GAS_MCP_AUTH = 'none';

const root = new URL('../', import.meta.url);
const source = new URL('gas-mcp-server/native/gas-delivery/', root);
const temporary = new URL(`.mcpack-test-${randomUUID()}/`, source);
const interpreter = process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python';
process.env.MCP_TEST_PYTHON = fileURLToPath(new URL(interpreter, source));
process.env.CHECKOUT_PYTHON = process.env.MCP_TEST_PYTHON;
process.env.CHECKOUT_SECRET = randomBytes(32).toString('hex');
process.env.CHECKOUT_TEST_SCHEMA = `checkout_test_${randomUUID().replaceAll('-', '')}`;
process.env.DEMO_CUSTOMER_ID = 'customer-a';
const db = testPool();
const read = path => readFile(new URL(path, root), 'utf8');
let server;
const tracking = process.argv.includes('--tracking');
try {
  const migrations = await Promise.all((await readdir(new URL('db/migrations/', root))).sort()
    .map(async name => ({ name, content: await read(`db/migrations/${name}`) })));
  await db.query(migrationSql(migrations));
  await db.query(seedSql(buildDataset()));
  await db.query(await read('db/workshops/02-serviceability.sql'));
  await mkdir(new URL('services/', temporary), { recursive: true });
  const files = ['handlers.mjs', 'coverage.py', 'guidance.mjs',
    ...(await readdir(new URL('services/', source))).filter(n => /\.(mjs|py)$/.test(n)).map(n => `services/${n}`)];
  for (const file of files) {
    const content = (await readFile(new URL(file, source), 'utf8')).replaceAll('gas_demo', process.env.CHECKOUT_TEST_SCHEMA);
    await writeFile(new URL(file, temporary), content);
  }
  // Preserve the real authored bindings; only SQL schema and Python executable vary.
  const manifest = JSON.parse(await readFile(new URL('mcpack.json', source), 'utf8'));
  if (tracking && !manifest.tools.some(tool => tool.name === 'get_order_tracking')) {
    // Until Diego authors it in Forge, exercise the documented contract in this disposable copy only.
    manifest.tools.push({ name: 'get_order_tracking', worker: 'main', handler: 'get_order_tracking',
      description: 'Consulta el seguimiento simulado de un pedido propio.',
      inputSchema: JSON.parse(await read('docs/workshops/10-dispatch/get_order_tracking.schema.json')) });
    const handler = new URL('handlers.mjs', temporary);
    await writeFile(handler, (await readFile(handler, 'utf8')).replace('tools: {',
      'tools: { async get_order_tracking(args, call) { return customerService.getOrderTracking(localActor, args, call); },'));
    console.log('Testing the Workshop 10 contract in a disposable binding; author/rehearse it separately in Forge.');
  }
  for (const worker of Object.values(manifest.workers))
    if (worker.runtime === 'python') worker.executable = process.env.MCP_TEST_PYTHON;
  await writeFile(new URL('mcpack.json', temporary), JSON.stringify(manifest));
  server = await serveHttp(fileURLToPath(new URL('mcpack.json', temporary)), {
    host: '127.0.0.1', port: 0, diagnostic: () => {}
  });
  const mcp = new Client({ name: 'forge-case-replay', version: '1.0.0' });
  try {
    await mcp.connect(new StreamableHTTPClientTransport(new URL(server.url)));
    const cases = JSON.parse(await read('gas-mcp-server/forge.cases.json')).cases;
    for (const item of cases) {
      const input = { name: item.tool, arguments: item.arguments };
      if (item.expect.mode === 'invalid-input') {
        await assert.rejects(mcp.callTool(input), error => error.code === -32602, item.name);
        continue;
      }
      const result = await mcp.callTool(input);
      assert.equal(Boolean(result.isError), item.expect.mode === 'tool-error', item.name);
      for (const field of item.expect.fields ?? []) {
        const actual = field.path.split('/').slice(1).reduce((value, key) => value?.[key.replaceAll('~1', '/').replaceAll('~0', '~')], result);
        assert.deepEqual(actual, field.value, `${item.name}: ${field.path}`);
      }
    }
    console.log(`Replayed ${cases.length} authored Forge cases through MCP. Forge's validation-pointer UI is not executed by this replay.`);
  } finally {
    await mcp.close();
  }
  const browser = process.argv.includes('--browser');
  const args = ['-m', 'unittest', 'discover', '-s', 'agent/tests', '-p', tracking ? 'test_tracking.py' : 'test_checkout_integration.py', '-v'];
  if (browser) args.push('-k', tracking ? 'test_browser_tracking' : 'test_browser_checkout');
  process.exitCode = await new Promise((resolve, reject) => {
    const child = spawn(fileURLToPath(new URL(`agent/${interpreter}`, root)), args, {
      cwd: fileURLToPath(root), stdio: 'inherit', timeout: 180000,
      env: { ...process.env, GAS_CHECKOUT_TEST_URL: server.url, GAS_CHECKOUT_BROWSER_TEST: browser ? '1' : '0',
        GAS_TRACKING_TEST: tracking ? '1' : '0',
        GAS_DISPATCH_MODULE: fileURLToPath(new URL('services/dispatch.py', temporary)) }
    });
    child.once('error', reject);
    child.once('exit', code => resolve(code ?? 1));
  });
  await db.query(await read('db/verify.sql'));
} finally {
  await server?.close();
  await db.query(`DROP SCHEMA ${process.env.CHECKOUT_TEST_SCHEMA} CASCADE`);
  await db.end();
  await rm(temporary, { recursive: true, force: true });
}
