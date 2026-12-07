import pg from 'pg';
import { createIdentityService } from './services/identity.mjs';
import { createCustomerService } from './services/customer-service.mjs';
import { createOrderService } from './services/order-service.mjs';

const { Pool } = pg;

export function createWorker(context) {
  if (process.env.APP_ENV !== 'local') {
    throw new Error('Este ejemplo requiere APP_ENV=local.');
  }

  const connectionString = process.env.DATABASE_URL;
  const url = new URL(connectionString ?? '');

  if (url.protocol !== 'postgresql:' || url.hostname !== '127.0.0.1'
      || url.pathname !== '/gas_delivery_demo' || url.search || url.hash) {
    throw new Error('Configura la base local de demostración.');
  }

  const pool = new Pool({
    connectionString,
    max: 2,
    connectionTimeoutMillis: 3000,
    statement_timeout: 5000
  });
  pool.on('error', () => context.log('Se perdió una conexión inactiva con la base local.'));

  const identity = createIdentityService(pool);
  const customerService = createCustomerService(pool);

  const orderService = createOrderService(pool, {
    secret: process.env.CHECKOUT_SECRET,
    python: process.env.CHECKOUT_PYTHON
  });

  return {
    tools: {
      async get_order_tracking(args, call) {
        return identity.run(call, actor => customerService.getOrderTracking(actor, args, call));
      },
      async quote_order(args, call) {
        return identity.run(call, actor => orderService.quoteOrder(actor, args, call));
      },
      async create_order(args, call) {
        return identity.run(call, actor => orderService.createOrder(actor, args, call));
      },
      async ["get_order"](args, call) {
        return identity.run(call, actor => customerService.getOrder(actor, args, call));
      },
      async ["list_my_orders"](args, call) {
        return identity.run(call, actor => customerService.listMyOrders(actor, args, call));
      },
      async ["get_my_profile"](args, call) {
        return identity.run(call, actor => customerService.getMyProfile(actor, call));
      },
      async list_products(args, call) {
        return identity.run(call, async () => {
          call.signal.throwIfAborted();
          const { rows } = await pool.query(`
            SELECT p.sku, p.name, p.category, p.material,
                   p.capacity_kg AS "capacityKg", p.price_minor AS "priceMinor",
                   p.currency, i.available
            FROM gas_demo.products p
            JOIN gas_demo.inventory i ON i.sku = p.sku
            WHERE p.active AND ($1::text IS NULL OR p.category = $1)
            ORDER BY p.sku
          `, [args.category ?? null]);

          call.signal.throwIfAborted();
          const result = {
            currency: 'UYU',
            count: rows.length,
            products: rows
          };

          return {
            content: [{ type: 'text', text: JSON.stringify(result) }],
            structuredContent: result
          };
        });
      }
    },
    async close() { await pool.end(); }
  };
}
