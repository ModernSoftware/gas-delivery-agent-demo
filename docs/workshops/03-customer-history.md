# Workshop 3: Current customer and owned order history

Goal: add `get_my_profile`, `list_my_orders` and `get_order` to the existing **main Node worker** through Forge. Together with the existing catalog and Python coverage tools, they give a future agent enough context to find an owned address and answer historical-order questions. No writes, model calls, login or AWS resources are added in this exercise.

Prerequisites: finish Workshop 2, strengthen its two error assertions, and pass the [mixed-language setup/checks](../testing.md#setup-and-troubleshooting). Keep `DEMO_CUSTOMER_ID=customer-a` for the primary cases. The source remains `gas-mcp-server/native/gas-delivery/`; no new runtime dependency is needed.

## 1. Agree on the read contract

| Tool | Inputs | Purpose |
| --- | --- | --- |
| `get_my_profile` | `{}` | Current customer number/name/status, owned address IDs and fixed scenario clock |
| `list_my_orders` | Optional `limit` (default 5, maximum 20), `cursor` | Newest-first order summaries with a next-page cursor |
| `get_order` | Required `order_id` | One owned order, historical line prices and chronological status events |

No schema accepts `customer_id`. An internal actor object is passed separately to the service; today the worker gets it from local configuration. Later MCPack will supply trusted per-call identity, which the application maps to that actor. Neither an address/order ID nor a displayed customer number is proof of identity.

Read policy for this lab: known customers may read their own profile; pending customers may read their own (initially empty) history; disabled customers receive `CUSTOMER_DISABLED` for history. Unknown and foreign order IDs return the same `ORDER_NOT_FOUND` result. Order placement will separately require approval.

Pagination uses the last returned **owned order ID** as `nextCursor`. The server resolves its `(created_at, id)` tuple in SQL, orders both columns descending, and fetches strictly older rows. A cursor is a position, not a credential; a missing or foreign cursor returns `INVALID_CURSOR`. This avoids offset shifts when newer orders arrive. Deleting the anchor invalidates the cursor; updating ordering fields between pages is outside this read-only exercise.

## 2. Add the service module in VS Code

Create `gas-mcp-server/native/gas-delivery/services/customer-service.mjs` with this supplied code. The `services/` layout matches Diego's Workshop 3 implementation and stays inside the exportable source. Forge's code editor currently focuses on declared worker modules; a helper file belongs in VS Code.

```js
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
```

The transaction keeps each response consistent across its reads. Ownership is established before reading an order's items/events in the same transaction. The service reads stored price/address snapshots; it never recalculates old orders using today's catalog. Existing pool statement timeouts still apply. Unexpected errors remain private runtime diagnostics.

## 3. Declare and wire the tools through Forge

For each tool, select the existing `gas-delivery` source and **Add a new handler to an existing worker**, choosing `main`. Preserve `list_products`, the `coverage` worker and its Python binding. Use these Spanish descriptions:

| Tool | Description |
| --- | --- |
| `get_my_profile` | Obtiene el perfil y las direcciones guardadas del cliente actual y la fecha de referencia de la demostración. No cambia de cliente. |
| `list_my_orders` | Lista los pedidos del cliente actual, del más reciente al más antiguo, con paginación. No crea ni modifica pedidos. |
| `get_order` | Consulta un pedido del cliente actual, sus importes históricos y los eventos de entrega simulada. |

Input schema for `get_my_profile`:

```json
{"type":"object","properties":{},"additionalProperties":false}
```

Input schema for `list_my_orders`:

```json
{
  "type":"object",
  "properties":{
    "limit":{"type":"integer","minimum":1,"maximum":20,"description":"Cantidad máxima de pedidos; por defecto 5."},
    "cursor":{"type":"string","minLength":1,"maxLength":100,"description":"nextCursor devuelto por la página anterior; omitir en la primera página."}
  },
  "additionalProperties":false
}
```

Input schema for `get_order`:

```json
{
  "type":"object",
  "properties":{
    "order_id":{"type":"string","minLength":1,"maxLength":100,"description":"ID de un pedido, por ejemplo ORD-DEMO-0025."}
  },
  "required":["order_id"],
  "additionalProperties":false
}
```

In `handlers.mjs`, add this import beside `pg`:

```js
import { createCustomerService } from './services/customer-service.mjs';
```

Inside `createWorker`, after pool setup and before its existing return, add:

```js
const customerId = process.env.DEMO_CUSTOMER_ID;

if (!/^customer-[a-e]$/.test(customerId ?? ''))
  throw new Error('Configura un cliente ficticio válido.');

const localActor = Object.freeze({ customerId });
const customerService = createCustomerService(pool);
```

Replace each generated placeholder with its matching wrapper in the existing `tools` object. The following fragment contains all three; do not duplicate keys that Forge has already inserted. Preserve `list_products` and the existing `close()` hook:

```js
async get_my_profile(args, call) {
  return customerService.getMyProfile(localActor, call);
},
async list_my_orders(args, call) {
  return customerService.listMyOrders(localActor, args, call);
},
async get_order(args, call) {
  return customerService.getOrder(localActor, args, call);
}
```

Save/reload and reconnect Inspector. Five tools should be visible: two existing tools plus these three. The service assumes MCPack validates each declared schema; do not expose it as a separate unvalidated HTTP API.

## 4. Save focused cases

Keep `customer-a` configured for this main case collection. In the following table, paths are relative to `/structuredContent` unless explicitly marked as validation paths. Use exact fields, not the entire profile/address list, so later additions do not break unrelated assertions.

| Tool/input | Expected outcome | Assertion |
| --- | --- | --- |
| Profile `{}` | Successful tool result | `/customer/customerNumber` = `"CLI-DEMO-0001"`; `/customer/status` = `"approved"`; `/addresses/0/id` = `"address-a"`; `/demoNow` = `"2026-11-17T12:00:00.000Z"` |
| Profile `{"customer_id":"customer-b"}` | Input rejected before dispatch | validation path `/customer_id` |
| List `{}` | Successful tool result | `/count` = `5`; `/orders/0/id` = `"ORD-DEMO-0025"`; `/nextCursor` = `"ORD-DEMO-0009"` |
| List `{"cursor":"ORD-DEMO-0009"}` | Successful tool result | `/count` = `2`; `/orders/0/id` = `"ORD-DEMO-0005"`; `/orders/1/id` = `"ORD-DEMO-0001"`; `/nextCursor` = `null` |
| List `{"cursor":"ORD-DEMO-0001"}` | Successful tool result | `/count` = `0`; `/nextCursor` = `null` |
| List `{"limit":3}` | Successful tool result | `/count` = `3`; IDs `ORD-DEMO-0025`, `ORD-DEMO-0021`, `ORD-DEMO-0017`; `/nextCursor` = `"ORD-DEMO-0017"` |
| List `{"cursor":"ORD-DEMO-0009","limit":1}` | Successful tool result | `/count` = `1`; `/orders/0/id` = `"ORD-DEMO-0005"`; `/nextCursor` = `"ORD-DEMO-0005"` |
| List `{"limit":0}` | Input rejected before dispatch | validation path `/limit` |
| List `{"cursor":"ORD-DEMO-0024"}` | MCP tool error | `/code` = `"INVALID_CURSOR"` (foreign order) |
| List `{"cursor":"ORD-DEMO-9999"}` | MCP tool error | same code/message as foreign cursor |
| Order `{"order_id":"ORD-DEMO-0025"}` | Successful tool result | `/order/status` = `"out_for_delivery"`; `/order/totalMinor` = `110000`; `/order/trackingNumber` = `"SEG-DEMO-0025"`; `/order/events/2/status` = `"out_for_delivery"` |
| Order `{"order_id":"ORD-DEMO-0001"}` | Successful tool result | `/order/items/0/unitPriceMinor` = `94000`; `/order/items/0/quantity` = `2`; `/order/totalMinor` = `203000` |
| Order `{"order_id":"ORD-DEMO-0024"}` | MCP tool error | `/code` = `"ORDER_NOT_FOUND"` (foreign order) |
| Order `{"order_id":"ORD-DEMO-9999"}` | MCP tool error | same code/message as foreign order |
| Order `{}` | Input rejected before dispatch | validation path `/order_id` |

For example, the old-price assertion in **Expected fields (JSON)** is:

```json
[{"path":"/structuredContent/order/items/0/unitPriceMinor","value":94000}]
```

After saving the main cases, perform separate manual identity checks. Restart Forge from a terminal with the selected `DEMO_CUSTOMER_ID` (also keep `APP_ENV`/`DATABASE_URL`), then reconnect Inspector:

- `customer-b`: `get_order` for `ORD-DEMO-0024` succeeds; `ORD-DEMO-0025` returns `ORDER_NOT_FOUND`.
- `customer-c`: profile status is `pending_review`; list returns count 0 and `nextCursor: null`.
- `customer-e`: profile status is `disabled`; list/order return `CUSTOMER_DISABLED`.

Do not put these alternate-identity expectations into the customer-a batch: Forge cases save tool arguments, not environment changes. Restore `customer-a` and restart/reconnect before rerunning the main cases. No tool argument changes the caller identity.

## 5. Verify and commit

Run `npm run check`, `npm test`, `npm run db:verify` and `npm run test:mcp` from the repository root. The seven integration tests now call all five tools, including pagination, historical prices, exact foreign/missing errors and the separate customer-b/c/e policies above. They run the committed worker bindings through standalone MCPack. These checks do not replace running the cases/Inspector calls in Forge. See the [review follow-up](../testing.md#workshop-3-review-follow-up) for the exact field assertions now saved in all six business-error cases.

For an independent database comparison:

```sh
docker compose exec -T db psql -X -U demo -d gas_delivery_demo -c "SELECT id,status,total_minor FROM gas_demo.orders WHERE customer_id='customer-a' ORDER BY created_at DESC,id DESC;"
```

Commit the new helper, updated Node worker and manifest, and cases saved through Forge. Keep the existing Python worker/dependencies. There is no schema migration or reseed requirement for this workshop.

Done means the agent-facing tools can discover the current customer's addresses, page through all seven of Ana's orders, retrieve historical values and reject foreign ownership. Next, [Workshop 4](04-agent-guidance.md) supplies an MCP resource and prompt for the local Strands read-only walkthrough; quote/order writes remain a separate milestone.
