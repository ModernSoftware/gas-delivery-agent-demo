import { randomBytes } from 'node:crypto';
import { existsSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import { resolve } from 'node:path';
import { localConfig } from './lib/local-config.mjs';
import { createIsolatedPack } from '../tests/support/isolated-pack.mjs';

// Baseline suites retain the original local-authoring contract.
process.env.GAS_IDENTITY_MODE = 'local';
process.env.GAS_MCP_AUTH = 'none';

const root = fileURLToPath(new URL('../', import.meta.url));
const source = new URL('../gas-mcp-server/native/gas-delivery/', import.meta.url);
let isolated;

try {
  const [major, minor] = process.versions.node.split('.').map(Number);

  if (major < 22 || (major === 22 && minor < 17))
    throw new Error('Use Node 22.17+ for this repository. Check the active terminal with node --version.');

  try {
    import.meta.resolve('@modelcontextprotocol/sdk/client/index.js');
    import.meta.resolve('@modern-software/mcpack');
  } catch {
    throw new Error('Missing root MCP test dependencies. From the repository root run: npm ci --include=dev');
  }

  try {
    createRequire(new URL('package.json', source)).resolve('pg');
  } catch {
    throw new Error('Missing native Node dependency. Run: npm ci --prefix gas-mcp-server/native/gas-delivery');
  }

  const python = process.env.MCP_TEST_PYTHON
    ? resolve(root, process.env.MCP_TEST_PYTHON)
    : fileURLToPath(new URL(process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python', source));

  if (!existsSync(python))
    throw new Error('Create the native source .venv and install its requirements.txt. See docs/testing.md#setup-and-troubleshooting.');

  const imports = spawnSync(python, ['-c', 'import psycopg; import shapely'], {
    cwd: root,
    stdio: 'ignore',
    timeout: 15000
  });

  if (imports.error || imports.status !== 0)
    throw new Error('The test Python interpreter cannot import psycopg/shapely. Install the native requirements.txt into that interpreter.');

  localConfig();

  const checkout = process.argv.includes('--checkout');

  // Checkout already owns a disposable schema; the older read suite now does too.
  if (!checkout) {
    isolated = await createIsolatedPack(python);
    console.log('MCP checks use an isolated seed; workshop orders and stock are preserved.');
  }

  const result = spawnSync(process.execPath, ['--test', checkout ? 'tests/checkout.integration.mjs' : 'tests/mcp.integration.mjs'], {
    cwd: root,
    env: { ...process.env, MCP_TEST_PYTHON: python, CHECKOUT_PYTHON: python,
      CHECKOUT_SECRET: randomBytes(32).toString('hex'), GAS_MCP_TEST_MANIFEST: isolated?.manifestPath ?? '' },
    stdio: 'inherit'
  });

  if (result.error)
    throw new Error('Could not start the MCP integration test process.');

  process.exitCode = result.status ?? 1;
} catch (error) {
  // These messages are controlled setup guidance, never child-process diagnostics.
  console.error(error instanceof TypeError ? 'Check the local .env configuration.' : error.message);
  process.exitCode = 1;
} finally {
  await isolated?.close();
}
