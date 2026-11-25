// Test-only binding. Never included in a Forge export or the agent tool list.
import { createRequire } from 'node:module';
import { createOrderService } from '../../gas-mcp-server/native/gas-delivery/services/order-service.mjs';

export function testPool() {
  const schema = process.env.CHECKOUT_TEST_SCHEMA;
  if (!/^checkout_test_[a-f0-9]{32}$/.test(schema ?? '')) throw new Error('Invalid test schema');
  const require = createRequire(new URL('../../gas-mcp-server/native/gas-delivery/package.json', import.meta.url));
  const { Pool } = require('pg');
  const pool = new Pool({ connectionString: process.env.DATABASE_URL, max: 8, statement_timeout: 10000 });
  pool.on('error', () => {});
  const rewrite = sql => sql.replaceAll('gas_demo', schema);
  return {
    query: (sql, args) => pool.query(rewrite(sql), args),
    async connect() {
      const client = await pool.connect();
      return { query: (sql, args) => client.query(rewrite(sql), args), release: () => client.release() };
    },
    end: () => pool.end()
  };
}

export function createWorker() {
  const pool = testPool();
  const service = createOrderService(pool, { secret: process.env.CHECKOUT_SECRET, python: process.env.MCP_TEST_PYTHON });
  const actor = { customerId: process.env.DEMO_CUSTOMER_ID };
  return {
    tools: {
      quote_order: (args, call) => service.quoteOrder(actor, args, call),
      create_order: (args, call) => service.createOrder(actor, args, call)
    },
    close: () => pool.end()
  };
}
