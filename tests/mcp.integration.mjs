import assert from 'node:assert/strict';
import { fileURLToPath } from 'node:url';
import test from 'node:test';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { StdioClientTransport } from '@modelcontextprotocol/sdk/client/stdio.js';
import { localConfig } from '../scripts/lib/local-config.mjs';

test('catalog discovery, database reads and input rejection through standalone MCP', { timeout: 30000 }, async () => {
  localConfig();

  const cli = fileURLToPath(new URL('./cli.js', import.meta.resolve('@modern-software/mcpack')));
  const manifest = fileURLToPath(new URL('../gas-mcp-server/native/gas-delivery/mcpack.json', import.meta.url));
  const transport = new StdioClientTransport({
    command: process.execPath,
    args: [cli, 'serve', manifest],
    env: {
      ...process.env,
      APP_ENV: 'local',
      DATABASE_URL: process.env.DATABASE_URL,
      DEMO_CUSTOMER_ID: process.env.DEMO_CUSTOMER_ID
    },
    stderr: 'pipe'
  });
  const client = new Client({ name: 'gas-demo-protocol-check', version: '0.1.0' });

  // Diagnostics remain private; never echo a connection string in test failures.
  transport.stderr?.resume();

  try {
    await client.connect(transport);

    const catalog = (await client.listTools()).tools.find(tool => tool.name === 'list_products');

    assert.ok(catalog, 'list_products must be discoverable');
    assert.equal(catalog.inputSchema.additionalProperties, false);

    for (const [category, count, firstSku] of [
      [undefined, 5, 'COCINA-PORTATIL'],
      ['cylinder_exchange', 3, 'EX-ACERO-13'],
      ['filled_cylinder', 1, 'NV-ACERO-13'],
      ['portable_stove', 1, 'COCINA-PORTATIL']
    ]) {
      const result = await client.callTool({
        name: 'list_products',
        arguments: category ? { category } : {}
      });

      assert.notEqual(result.isError, true);
      assert.equal(result.structuredContent.count, count);
      assert.equal(result.structuredContent.currency, 'UYU');
      assert.equal(result.structuredContent.products[0].sku, firstSku);
      assert.deepEqual(JSON.parse(result.content[0].text), result.structuredContent);

      if (category === 'cylinder_exchange')
        assert.equal(result.structuredContent.products[0].priceMinor, 95000);
    }

    for (const args of [{ category: 'industrial' }, { customer_id: 'customer-b' }]) {
      await assert.rejects(
        client.callTool({ name: 'list_products', arguments: args }),
        error => error.code === -32602 && error.data?.mcpackCode === 'INVALID_ARGUMENTS',
        'Direct MCP callers must receive the schema-validation protocol error'
      );
    }

    const afterInvalid = await client.callTool({ name: 'list_products', arguments: {} });

    assert.notEqual(afterInvalid.isError, true);
    assert.equal(afterInvalid.structuredContent.count, 5);
  } finally {
    await client.close();
    await transport.close();
  }
});
