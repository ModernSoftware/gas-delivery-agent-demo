import { randomUUID } from 'node:crypto';
import { readFile, writeFile, unlink } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { StdioClientTransport } from '@modelcontextprotocol/sdk/client/stdio.js';

export async function withMcp(customerId, run) {
  const source = new URL('../../gas-mcp-server/native/gas-delivery/', import.meta.url);
  const manifest = JSON.parse(await readFile(new URL('mcpack.json', source), 'utf8'));

  if (!process.env.MCP_TEST_PYTHON)
    throw new Error('Run npm run test:mcp so the Python environment is checked first.');

  for (const worker of Object.values(manifest.workers)) {
    if (worker.runtime === 'python')
      worker.executable = process.env.MCP_TEST_PYTHON;
  }

  // Keep the source root and all bindings intact; only the test interpreter varies.
  // A unique adjacent manifest lets the standalone CLI run without editing Forge's file.
  const temporary = new URL(`.mcpack-test-${randomUUID()}.json`, source);

  await writeFile(temporary, JSON.stringify(manifest), { flag: 'wx', mode: 0o600 });

  const cli = fileURLToPath(new URL('./cli.js', import.meta.resolve('@modern-software/mcpack')));
  const transport = new StdioClientTransport({
    command: process.execPath,
    args: [cli, 'serve', fileURLToPath(temporary)],
    env: { ...process.env, DEMO_CUSTOMER_ID: customerId },
    stderr: 'pipe'
  });
  const client = new Client({ name: 'gas-demo-protocol-check', version: '0.1.0' });

  // Worker diagnostics can contain private details; setup checks provide safe guidance.
  transport.stderr?.resume();

  try {
    try {
      await client.connect(transport);
    } catch {
      throw new Error('MCPack startup failed. Check the native manifest/modules in Forge and docs/testing.md#setup-and-troubleshooting.');
    }

    await run(client);
  } finally {
    try {
      await client.close();
    } finally {
      try {
        await transport.close();
      } finally {
        await unlink(temporary);
      }
    }
  }
}
