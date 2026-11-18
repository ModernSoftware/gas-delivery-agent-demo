export function createCustomerService(pool) {
  const success = value => ({
    content: [{ type: 'text', text: JSON.stringify(value) }],
    structuredContent: value
  });

  const failure = (code, message) => ({
    ...success({ code, message }),
    isError: true
  });

  async function read(actor, call, allowDisabled, operation) {
    call.signal.throwIfAborted();

    if (!actor || typeof actor.customerId !== 'string' || !actor.customerId)
      throw new Error('Se requiere un cliente resuelto por la aplicación.');

    const client = await pool.connect();

    try {
      await client.query('BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY');

      const { rows } = await client.query(`
        SELECT id, customer_number AS "customerNumber", display_name AS "displayName", kind, status
        FROM gas_demo.customers WHERE id = $1
      `, [actor.customerId]);

      const customer = rows[0];
      let response;

      if (!customer)
        response = failure('CUSTOMER_NOT_FOUND', 'No se encontró el cliente configurado.');
      else if (!allowDisabled && customer.status === 'disabled')
        response = failure('CUSTOMER_DISABLED', 'La cuenta está deshabilitada para consultar pedidos.');
      else
        response = await operation(client, customer);

      call.signal.throwIfAborted();
      await client.query('COMMIT');

      return response;
    } catch (error) {
      try {
        await client.query('ROLLBACK');
      } catch {
        // The original error is the useful diagnostic; release still runs below.
      }

      throw error;
    } finally {
      client.release();
    }
  }

  const orderSummary = row => ({
    id: row.id,
    trackingNumber: row.trackingNumber,
    status: row.status,
    currency: row.currency,
    totalMinor: row.totalMinor,
    createdAt: row.createdAt.toISOString()
  });

  return {
    async getMyProfile(actor, call) {
      return read(actor, call, true, async (client, customer) => {
        const addresses = await client.query(`
          SELECT id, label, latitude::float8 AS latitude, longitude::float8 AS longitude,
                 zone_id AS "zoneId"
          FROM gas_demo.addresses WHERE customer_id = $1 ORDER BY id
        `, [actor.customerId]);

        const metadata = await client.query(`
          SELECT demo_now AS "demoNow", locale, timezone
          FROM gas_demo.demo_metadata WHERE scenario_id = 'montevideo-v1' AND synthetic
        `);

        const scenario = metadata.rows[0];

        if (!scenario)
          throw new Error('Inicializa el escenario de demostración.');

        return success({
          customer: {
            customerId: customer.id,
            customerNumber: customer.customerNumber,
            displayName: customer.displayName,
            kind: customer.kind,
            status: customer.status
          },
          addresses: addresses.rows,
          demoNow: scenario.demoNow.toISOString(),
          locale: scenario.locale,
          timezone: scenario.timezone
        });
      });
    },

    async listMyOrders(actor, args, call) {
      return read(actor, call, false, async client => {
        const limit = args.limit ?? 5;
        const cursor = args.cursor ?? null;

        if (cursor !== null) {
          const anchor = await client.query(
            'SELECT id FROM gas_demo.orders WHERE id = $1 AND customer_id = $2',
            [cursor, actor.customerId]
          );

          if (!anchor.rowCount)
            return failure('INVALID_CURSOR', 'La página solicitada no está disponible para tus pedidos.');
        }

        const { rows } = await client.query(`
          SELECT o.id, o.tracking_number AS "trackingNumber", o.status, o.currency,
                 o.total_minor AS "totalMinor", o.created_at AS "createdAt"
          FROM gas_demo.orders o
          WHERE o.customer_id = $1 AND ($2::text IS NULL OR (o.created_at, o.id) < (
            SELECT created_at, id FROM gas_demo.orders WHERE id = $2 AND customer_id = $1
          ))
          ORDER BY o.created_at DESC, o.id DESC LIMIT $3
        `, [actor.customerId, cursor, limit + 1]);

        const page = rows.slice(0, limit);

        return success({
          orders: page.map(orderSummary),
          count: page.length,
          nextCursor: rows.length > limit ? page.at(-1).id : null
        });
      });
    },

    async getOrder(actor, args, call) {
      return read(actor, call, false, async client => {
        const { rows } = await client.query(`
          SELECT id, tracking_number AS "trackingNumber", status, currency,
                 total_minor AS "totalMinor", created_at AS "createdAt", updated_at AS "updatedAt",
                 address_snapshot AS "addressSnapshot", subtotal_minor AS "subtotalMinor",
                 delivery_fee_minor AS "deliveryFeeMinor", payment_mode AS "paymentMode",
                 payment_status AS "paymentStatus"
          FROM gas_demo.orders WHERE id = $1 AND customer_id = $2
        `, [args.order_id, actor.customerId]);

        const order = rows[0];

        if (!order)
          return failure('ORDER_NOT_FOUND', 'No se encontró ese pedido entre tus pedidos.');

        const items = await client.query(`
          SELECT line_number AS "lineNumber", sku, product_name AS "productName", quantity,
                 unit_price_minor AS "unitPriceMinor", line_total_minor AS "lineTotalMinor"
          FROM gas_demo.order_items WHERE order_id = $1 ORDER BY line_number
        `, [order.id]);

        const events = await client.query(`
          SELECT sequence, status, occurred_at AS "occurredAt", description
          FROM gas_demo.order_events WHERE order_id = $1 ORDER BY sequence
        `, [order.id]);

        return success({
          order: {
            ...orderSummary(order),
            updatedAt: order.updatedAt.toISOString(),
            addressSnapshot: order.addressSnapshot,
            subtotalMinor: order.subtotalMinor,
            deliveryFeeMinor: order.deliveryFeeMinor,
            paymentMode: order.paymentMode,
            paymentStatus: order.paymentStatus,
            items: items.rows,
            events: events.rows.map(event => ({ ...event, occurredAt: event.occurredAt.toISOString() }))
          }
        });
      });
    }
  };
}
