import pg from 'pg';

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

  return {
    tools: {
      async list_products(args, call) {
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
      }
    },
    async close() { await pool.end(); }
  };
}
