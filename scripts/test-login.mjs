// Isolated authorization-code/PKCE + real gas pack, never real Cognito or paid inference.
import assert from 'node:assert/strict';
import { randomBytes } from 'node:crypto';
import { createServer } from 'node:net';
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { serveHttp } from '@modern-software/mcpack';
import { createIsolatedPack } from '../tests/support/isolated-pack.mjs';
import { startBrowserIssuer } from '../tests/support/browser-issuer.mjs';

const root = new URL('../', import.meta.url);
const interpreter = process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python';
const python = process.env.MCP_TEST_PYTHON ?? fileURLToPath(new URL(`gas-mcp-server/native/gas-delivery/${interpreter}`, root));
process.env.GAS_IDENTITY_MODE = 'jwt';
process.env.DEMO_CUSTOMER_ID = 'customer-e';
process.env.CHECKOUT_PYTHON = python;
process.env.CHECKOUT_SECRET = randomBytes(32).toString('hex');
let pack, server, issuer;
try {
  const reservation = createServer();
  await new Promise(resolve => reservation.listen(0, 'localhost', resolve));
  const port = reservation.address().port;
  await new Promise(resolve => reservation.close(resolve));
  const resource = `http://localhost:${port}/mcp`;
  issuer = await startBrowserIssuer(resource);
  pack = await createIsolatedPack(python);
  for (const [subject, customer] of [['user-ana', 'customer-a'], ['user-comercio', 'customer-b']])
    await pack.query(`INSERT INTO gas_demo.customer_identities (issuer,subject,client_id,customer_id)
      VALUES ($1,$2,'browser-app',$3)`, [issuer.issuer, subject, customer]);
  server = await serveHttp(pack.manifestPath, { host: 'localhost', port, diagnostic: () => {}, jwt: {
    profile: 'cognito-access', issuer: issuer.issuer, jwksUri: issuer.issuer + '/.well-known/jwks.json',
    resource, requiredScopes: [resource+'/invoke'], clientIds: ['browser-app'], allowInsecureLoopback: true,
    clockToleranceSeconds: 0
  } });
  const args = ['-m','unittest','discover','-s','agent/tests','-p','test_browser_login.py','-v'];
  if (process.argv.includes('--browser')) args.push('-k','BrowserLoginTests.test_browser');
  const status = await new Promise((resolve, reject) => {
    const child = spawn(fileURLToPath(new URL(`agent/${interpreter}`, root)), args, {
      cwd: fileURLToPath(root), stdio: 'inherit', timeout: 180000, env: { ...process.env,
        GAS_LOGIN_TEST_URL: resource, GAS_LOGIN_ISSUER: issuer.issuer, GAS_LOGIN_DOMAIN: issuer.domain,
        GAS_LOGIN_BROWSER: process.argv.includes('--browser') ? '1' : '0', GAS_MCP_AUTH: 'none'
      }
    }); child.once('error', reject); child.once('exit', resolve);
  });
  assert.equal(status, 0);
  if (!process.argv.includes('--browser')) {
    const rows = (await pack.query(`SELECT o.customer_id,o.address_id,o.total_minor,count(*)::int AS n
      FROM gas_demo.orders o JOIN gas_demo.order_requests r ON r.order_id=o.id
      GROUP BY o.customer_id,o.address_id,o.total_minor ORDER BY o.customer_id`)).rows;
    assert.deepEqual(rows, [
      { customer_id:'customer-a', address_id:'address-a', total_minor:110000, n:1 },
      { customer_id:'customer-b', address_id:'address-b', total_minor:115000, n:1 }
    ]);
    assert.equal((await pack.query("SELECT available FROM gas_demo.inventory WHERE sku='EX-ACERO-13'")).rows[0].available, 10);
  }
  console.log('PASS: login por usuario, PKCE, tokens verificados, aislamiento y confirmación. Sin Cognito ni inferencia.');
} finally { await server?.close(); await pack?.close(); await issuer?.close(); }
