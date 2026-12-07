import { existsSync } from 'node:fs';
import { randomBytes } from 'node:crypto';
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { resolve } from 'node:path';
import { serveHttp } from '@modern-software/mcpack';
import { localConfig } from './lib/local-config.mjs';
import { createIsolatedPack } from '../tests/support/isolated-pack.mjs';

// Baseline suites retain the original local-authoring contract.
process.env.GAS_IDENTITY_MODE = 'local';
process.env.GAS_MCP_AUTH = 'none';

const root = fileURLToPath(new URL('../', import.meta.url));
const source = new URL('../gas-mcp-server/native/gas-delivery/', import.meta.url);
const interpreter = process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python';
const nativePython = process.env.MCP_TEST_PYTHON
  ? resolve(root, process.env.MCP_TEST_PYTHON)
  : fileURLToPath(new URL(interpreter, source));
const agentPython = fileURLToPath(new URL(`../agent/${interpreter}`, import.meta.url));
const browserTest = process.argv.includes('--browser');
let server;
let isolated;

try {
  localConfig();

  if (!existsSync(nativePython) || !existsSync(agentPython))
    throw new Error('Install the native Python requirements and run uv sync --project agent --locked first.');

  isolated = await createIsolatedPack(nativePython);
  console.log('Agent checks use an isolated seed; workshop orders and stock are preserved.');

  // Only this test process selects customer-a; .env and Forge remain unchanged.
  process.env.DEMO_CUSTOMER_ID = 'customer-a';
  process.env.CHECKOUT_SECRET = randomBytes(32).toString('hex');
  process.env.CHECKOUT_PYTHON = nativePython;
  server = await serveHttp(isolated.manifestPath, {
    host: '127.0.0.1',
    port: 0,
    diagnostic: () => {}
  });

  process.exitCode = await new Promise((resolveExit, reject) => {
    const arguments_ = ['-m', 'unittest', 'discover', '-s', 'agent/tests', '-v'];

    if (browserTest)
      arguments_.push('-p', 'test_web.py', '-k', 'test_browser_widget');

    const child = spawn(agentPython, arguments_, {
      cwd: root,
      env: {
        ...process.env,
        GAS_AGENT_TEST_URL: server.url,
        GAS_AGENT_BROWSER_TEST: browserTest ? '1' : '0'
      },
      stdio: 'inherit',
      timeout: 120000
    });

    child.once('error', reject);
    child.once('exit', code => resolveExit(code ?? 1));
  });
} catch {
  console.error('Agent checks could not start. Verify local DB/native setup, root npm ci and uv sync --project agent --locked.');
  process.exitCode = 1;
} finally {
  try {
    await server?.close();
  } finally {
    await isolated?.close();
  }
}
