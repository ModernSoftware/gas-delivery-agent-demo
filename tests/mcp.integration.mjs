import assert from 'node:assert/strict';
import test from 'node:test';
import { randomUUID } from 'node:crypto';
import { withMcp } from './support/mcp-session.mjs';
import { createIsolatedPack } from './support/isolated-pack.mjs';
import { confirmationToken } from '../gas-mcp-server/native/gas-delivery/services/checkout-auth.mjs';
import { localConfig } from '../scripts/lib/local-config.mjs';

test('checkout in a second pack cannot change this suite\'s seed or be reset by its reads', { timeout: 30000 }, async () => {
  const other = await createIsolatedPack(process.env.MCP_TEST_PYTHON);

  async function facts(client, count, available) {
    const history = await client.callTool({ name: 'list_my_orders', arguments: { limit: 10 } });
    const catalog = await client.callTool({ name: 'list_products', arguments: { category: 'cylinder_exchange' } });

    assert.notEqual(history.isError, true);
    assert.notEqual(catalog.isError, true);
    assert.equal(history.structuredContent.orders.length, count);
    assert.equal(catalog.structuredContent.products[0].available, available);
  }

  try {
    await withMcp('customer-a', async client => {
      const quoted = await client.callTool({ name: 'quote_order', arguments: {
        address_id: 'address-a', items: [{ sku: 'EX-ACERO-13', quantity: 2 }]
      } });

      assert.notEqual(quoted.isError, true);
      const quote = quoted.structuredContent.quote;
      const key = randomUUID();
      const created = await client.callTool({ name: 'create_order', arguments: {
        quote_id: quote.id, idempotency_key: key,
        confirmation_token: confirmationToken(process.env.CHECKOUT_SECRET, 'customer-a', quote.id, quote.digest, key)
      } });

      assert.notEqual(created.isError, true);
      await facts(client, 8, 10);
      await withMcp('customer-a', baseline => facts(baseline, 7, 12));
      await facts(client, 8, 10);
    }, other.manifestPath);
  } finally {
    await other.close();
  }
});

test('guidance discovery, resource URI and rendered prompt agree', { timeout: 30000 }, async () => {
  await withMcp('customer-a', async client => {
    const uri = 'mcpack://gas-delivery/demo_policy';
    const declaration = (await client.listResources()).resources.find(resource => resource.name === 'demo_policy');

    assert.equal(declaration?.uri, uri);
    assert.equal(declaration.mimeType, 'application/json');

    const result = await client.readResource({ uri });
    const policy = JSON.parse(result.contents[0].text);

    assert.equal(result.contents.length, 1);
    assert.equal(result.contents[0].uri, uri);
    assert.equal(result.contents[0].mimeType, declaration.mimeType);
    assert.equal(policy.synthetic, true);
    assert.equal(policy.money.minorUnitsPerMajor, 100);
    assert.equal(policy.scenarioClockTool, 'get_my_profile');
    assert.equal(policy.version, 3);
    assert.equal(policy.capabilities.simulatedTracking, true);
    assert.equal(policy.confirmation, 'application_only');
    assert.equal(policy.capabilities.quotes, true);
    assert.equal(policy.capabilities.orderPlacement, true);

    for (const capability of ['cancellation', 'payments', 'liveGps'])
      assert.equal(policy.capabilities[capability], false);

    const prompt = (await client.listPrompts()).prompts.find(item => item.name === 'gas_delivery_assistant');

    assert.equal(prompt?.arguments?.find(argument => argument.name === 'question')?.required, true);

    for (const question of ['¿Cómo va mi pedido ORD-DEMO-0025?', 'Muéstrame todos mis pedidos anteriores.']) {
      const rendered = await client.getPrompt({ name: 'gas_delivery_assistant', arguments: { question } });

      assert.equal(rendered.messages.length, 1);
      assert.equal(rendered.messages[0].role, 'user');
      assert.equal(rendered.messages[0].content.type, 'text');
      assert.ok(rendered.messages[0].content.text.includes(uri));
      assert.ok(rendered.messages[0].content.text.endsWith(question));
      assert.ok(!rendered.messages[0].content.text.includes('gas://demo/policy'));
    }

    for (const args of [{}, { question: 'Hola', customer_id: 'customer-b' }]) {
      await assert.rejects(
        client.getPrompt({ name: 'gas_delivery_assistant', arguments: args }),
        error => error.code === -32602 && error.data?.mcpackCode === 'INVALID_ARGUMENTS'
      );
    }

    // The SDK rejects the malformed protocol shape before MCPack handles it.
    await assert.rejects(
      client.getPrompt({ name: 'gas_delivery_assistant', arguments: { question: 42 } }),
      error => [-32602, -32603].includes(error.code)
    );
    await assert.rejects(client.readResource({ uri: 'gas://demo/policy' }));
  });
});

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

test('profile and owned history preserve pagination boundaries and explicit limits', { timeout: 30000 }, async () => {
  await withMcp('customer-a', async client => {
    const call = (name, args = {}) => client.callTool({ name, arguments: args });
    const profile = await call('get_my_profile');

    assert.notEqual(profile.isError, true);
    assert.equal(profile.structuredContent.customer.customerNumber, 'CLI-DEMO-0001');
    assert.equal(profile.structuredContent.demoNow, '2026-11-17T12:00:00.000Z');
    assert.ok(profile.structuredContent.addresses.every(address => address.id.startsWith('address-a')));

    const first = (await call('list_my_orders')).structuredContent;
    const second = (await call('list_my_orders', { cursor: first.nextCursor })).structuredContent;

    assert.equal(first.count, 5);
    assert.equal(first.nextCursor, 'ORD-DEMO-0009');
    assert.equal(second.count, 2);
    assert.equal(second.nextCursor, null);
    assert.deepEqual([...first.orders, ...second.orders].map(order => order.id), [
      'ORD-DEMO-0025', 'ORD-DEMO-0021', 'ORD-DEMO-0017', 'ORD-DEMO-0013',
      'ORD-DEMO-0009', 'ORD-DEMO-0005', 'ORD-DEMO-0001'
    ]);
    assert.deepEqual((await call('list_my_orders', { cursor: 'ORD-DEMO-0001' })).structuredContent, {
      orders: [], count: 0, nextCursor: null
    });

    // Diego's additional cases: an explicit first-page limit and a limit plus cursor.
    const limited = (await call('list_my_orders', { limit: 3 })).structuredContent;
    const continued = (await call('list_my_orders', { cursor: 'ORD-DEMO-0009', limit: 1 })).structuredContent;

    assert.equal(limited.count, 3);
    assert.equal(limited.nextCursor, 'ORD-DEMO-0017');
    assert.equal(continued.count, 1);
    assert.equal(continued.orders[0].id, 'ORD-DEMO-0005');
    assert.equal(continued.nextCursor, 'ORD-DEMO-0005');
    assert.equal((await call('list_my_orders', { limit: 20 })).structuredContent.count, 7);

    for (const cursor of ['ORD-DEMO-0024', 'ORD-DEMO-9999']) {
      const result = await call('list_my_orders', { cursor });

      assert.equal(result.isError, true);
      assert.deepEqual(result.structuredContent, {
        code: 'INVALID_CURSOR',
        message: 'La página solicitada no está disponible para tus pedidos.'
      });
    }

    for (const [name, args] of [
      ['get_my_profile', { customer_id: 'customer-b' }],
      ['list_my_orders', { limit: 0 }],
      ['list_my_orders', { limit: 21 }],
      ['list_my_orders', { limit: 1.5 }],
      ['list_my_orders', { cursor: '' }],
      ['list_my_orders', { customer_id: 'customer-b' }]
    ]) {
      await assert.rejects(call(name, args), error => error.code === -32602 && error.data?.mcpackCode === 'INVALID_ARGUMENTS');
    }
  });
});

test('order details use stored history and do not expose another customer', { timeout: 30000 }, async () => {
  await withMcp('customer-a', async client => {
    const order = id => client.callTool({ name: 'get_order', arguments: { order_id: id } });
    const active = (await order('ORD-DEMO-0025')).structuredContent.order;
    const historical = (await order('ORD-DEMO-0001')).structuredContent.order;

    assert.equal(active.status, 'out_for_delivery');
    assert.equal(active.totalMinor, 110000);
    assert.equal(active.trackingNumber, 'SEG-DEMO-0025');
    assert.deepEqual(active.events.map(event => event.status), ['confirmed', 'assigned', 'out_for_delivery']);
    assert.equal(historical.items[0].unitPriceMinor, 94000);
    assert.equal(historical.items[0].quantity, 2);
    assert.equal(historical.totalMinor, 203000);

    for (const id of ['ORD-DEMO-0024', 'ORD-DEMO-9999']) {
      const result = await order(id);

      assert.equal(result.isError, true);
      assert.deepEqual(result.structuredContent, {
        code: 'ORDER_NOT_FOUND',
        message: 'No se encontró ese pedido entre tus pedidos.'
      });
    }

    await assert.rejects(
      client.callTool({ name: 'get_order', arguments: {} }),
      error => error.code === -32602 && error.data?.mcpackCode === 'INVALID_ARGUMENTS'
    );
  });
});

test('history respects customer-b ownership and pending/disabled read policies', { timeout: 30000 }, async () => {
  await withMcp('customer-b', async client => {
    const own = await client.callTool({ name: 'get_order', arguments: { order_id: 'ORD-DEMO-0024' } });
    const foreign = await client.callTool({ name: 'get_order', arguments: { order_id: 'ORD-DEMO-0025' } });

    assert.notEqual(own.isError, true);
    assert.equal(own.structuredContent.order.id, 'ORD-DEMO-0024');
    assert.equal(foreign.isError, true);
    assert.equal(foreign.structuredContent.code, 'ORDER_NOT_FOUND');
  });

  for (const [customerId, status] of [['customer-c', 'pending_review'], ['customer-e', 'disabled']]) {
    await withMcp(customerId, async client => {
      const profile = await client.callTool({ name: 'get_my_profile', arguments: {} });
      const history = await client.callTool({ name: 'list_my_orders', arguments: {} });

      assert.equal(profile.structuredContent.customer.status, status);

      if (status === 'pending_review') {
        assert.notEqual(history.isError, true);
        assert.deepEqual(history.structuredContent, { orders: [], count: 0, nextCursor: null });
      } else {
        assert.equal(history.isError, true);
        assert.equal(history.structuredContent.code, 'CUSTOMER_DISABLED');

        const detail = await client.callTool({ name: 'get_order', arguments: { order_id: 'ORD-DEMO-0004' } });

        assert.equal(detail.isError, true);
        assert.equal(detail.structuredContent.code, 'CUSTOMER_DISABLED');
      }
    });
  }
});
