import assert from 'node:assert/strict';
import test from 'node:test';
import { withMcp } from './support/mcp-session.mjs';
import { localConfig } from '../scripts/lib/local-config.mjs';

test('catalog discovery, database reads and input rejection through standalone MCP', { timeout: 30000 }, async () => {
  localConfig();

  await withMcp('customer-a', async client => {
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
  });
});

test('Python coverage, business errors and direct-client validation', { timeout: 30000 }, async () => {
  await withMcp('customer-a', async client => {
    const tools = (await client.listTools()).tools;

    assert.ok(tools.some(tool => tool.name === 'list_products'));
    assert.ok(tools.some(tool => tool.name === 'check_serviceability'));

    const coverage = addressId => client.callTool({
      name: 'check_serviceability',
      arguments: { address_id: addressId }
    });

    for (const [addressId, zoneId, fee] of [
      ['address-a', 'zone-a', 15000],
      ['address-a-zone-b', 'zone-b', 20000],
      ['address-a-boundary', 'zone-a', 15000]
    ]) {
      const result = await coverage(addressId);

      assert.notEqual(result.isError, true, 'Prepare the coverage fixtures with npm run db:coverage-fixtures');
      assert.equal(result.structuredContent.addressId, addressId);
      assert.equal(result.structuredContent.serviceable, true);
      assert.equal(result.structuredContent.zone.id, zoneId);
      assert.equal(result.structuredContent.deliveryFeeMinor, fee);
      assert.equal(result.structuredContent.currency, 'UYU');
      assert.deepEqual(JSON.parse(result.content[0].text), result.structuredContent);
    }

    const outside = await coverage('address-a-outside');

    assert.notEqual(outside.isError, true);
    assert.equal(outside.structuredContent.serviceable, false);
    assert.equal(outside.structuredContent.zone, null);
    assert.equal(outside.structuredContent.deliveryFeeMinor, null);
    assert.equal(outside.structuredContent.reason, 'OUTSIDE_SERVICE_AREA');

    const foreign = await coverage('address-b');
    const unknown = await coverage('address-unknown');

    assert.equal(foreign.isError, true);
    assert.equal(unknown.isError, true);
    assert.deepEqual(foreign.structuredContent, {
      code: 'ADDRESS_NOT_FOUND',
      message: 'No se encontró esa dirección entre tus direcciones guardadas.'
    });
    assert.deepEqual(unknown.structuredContent, foreign.structuredContent);

    for (const args of [{}, { address_id: '' }, { address_id: 'address-a', customer_id: 'customer-b' }]) {
      await assert.rejects(
        client.callTool({ name: 'check_serviceability', arguments: args }),
        error => error.code === -32602 && error.data?.mcpackCode === 'INVALID_ARGUMENTS'
      );
    }

    assert.equal((await coverage('address-a')).structuredContent.serviceable, true);
  });
});

test('a separate customer-b worker sees its own address and rejects address-a', { timeout: 30000 }, async () => {
  await withMcp('customer-b', async client => {
    const own = await client.callTool({ name: 'check_serviceability', arguments: { address_id: 'address-b' } });
    const foreign = await client.callTool({ name: 'check_serviceability', arguments: { address_id: 'address-a' } });

    assert.notEqual(own.isError, true);
    assert.equal(own.structuredContent.zone.id, 'zone-b');
    assert.equal(own.structuredContent.deliveryFeeMinor, 20000);
    assert.equal(foreign.isError, true);
    assert.equal(foreign.structuredContent.code, 'ADDRESS_NOT_FOUND');
  });
});
