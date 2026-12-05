import { fileURLToPath } from 'node:url';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { StdioClientTransport } from '@modelcontextprotocol/sdk/client/stdio.js';

export async function withMcp(customerId, run, manifestPath = process.env.GAS_MCP_TEST_MANIFEST) {
  if (!process.env.MCP_TEST_PYTHON || !manifestPath)
    throw new Error('Run npm run test:mcp to prepare the interpreter and isolated test pack.');

  const cli = fileURLToPath(new URL('./cli.js', import.meta.resolve('@modern-software/mcpack')));
  const transport = new StdioClientTransport({
    command: process.execPath,
    args: [cli, 'serve', manifestPath],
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
      await transport.close();
    }
  }
}
