# Workshop 8 — quote, confirm and create a fictitious order

Goal: author two Node tools in Forge, calculate coverage with Python, review an authoritative quote, explicitly confirm it, and verify the persisted order independently. This workshop uses no LLM inference or AWS resources. Keep the existing chat available for read-only questions; **chat messages cannot approve a purchase**.

This is the native write milestone of issue #5. The next increment connects these verified tools to an agent quote flow and a web confirmation card. We deliberately finish the Forge exercise before adding those UI bindings. Nothing in this PR automatically registers the new tools in your Forge project.

**Status:** the manual exercise is accepted; continue with [Workshop 9](09-agent-checkout.md) for agent quoting and web confirmation. The instructions below record the original read-only-chat milestone.

## 1. Prepare the local database and environment

From the repository root, with the normal local `.env` and native Python environment:

```sh
npm ci --include=dev
npm ci --prefix gas-mcp-server/native/gas-delivery
npm run db:up
npm run db:migrate
npm run db:seed
npm run db:coverage-fixtures
npm run db:verify
npm run check
npm test
npm run test:checkout
```

Migration `002_checkout.sql` adds durable quotes, idempotency records, inventory reservations and a bounded demo order sequence. Migration/seed preserve your existing work. `test:checkout` creates a randomly named **isolated schema**, runs actual MCP calls and SQL assertions, and drops only that schema. It does not consume your workshop stock. The automated bindings are test fixtures, not proof that your own Forge declarations work.

Create a local confirmation secret once; this command appends it to ignored `.env` without printing it:

```sh
node --env-file-if-exists=.env -e "if(process.env.CHECKOUT_SECRET) throw new Error('CHECKOUT_SECRET already exists'); require('fs').appendFileSync('.env', '\nCHECKOUT_SECRET='+require('crypto').randomBytes(32).toString('hex')+'\n')"
```

Add the absolute path to the native Python interpreter to `.env`. Windows/Git Bash example (adapt the repository path):

```dotenv
CHECKOUT_PYTHON="C:/repos/gas-delivery-agent-demo/gas-mcp-server/native/gas-delivery/.venv/Scripts/python.exe"
```

Linux/macOS: use the absolute native `.venv/bin/python` path. This interpreter must have the source's `requirements.txt` installed. The Node service runs its private `services/quote-coverage.py` helper with `execFile`, without a shell. It sends saved coordinates and database zones, not model-provided coverage. The policy matches the existing Python tool: polygon boundaries count as covered; overlaps choose the first zone ID; `addresses.zone_id` is not the coverage oracle.

Forge must inherit these variables from its launching terminal. In Git Bash/bash, load your own `.env` before launching Forge with your usual command:

```sh
set -a
source .env
set +a
```

Restart an already running Forge process to pick up new environment variables. Keep the host on loopback. Never put the secret in a schema, prompt, named test input, exported manifest, Git commit or model message. Only the local checkout and the Node worker need it. This shared secret authenticates **local application confirmation**, not customer login; JWT identity remains mandatory before public access.

## 2. Author the two tools in Forge

Open the existing `gas-mcp-server` project. Create each tool in the `gas-delivery` native source, adding its handler to the existing `main` worker. Retain the five existing tools and all named cases.

| Name | Spanish description | Schema to paste in JSON mode |
| --- | --- | --- |
| `quote_order` | Cotiza productos para una dirección guardada del cliente actual. Calcula precios y entrega en el servidor; vence en diez minutos y no reserva existencias ni crea pedidos. | [quote_order.schema.json](08-checkout/quote_order.schema.json) |
| `create_order` | Crea un pedido ficticio a partir de una cotización confirmada por el checkout local. Requiere autorización de la aplicación y una clave de idempotencia; no acepta identidad, precios ni aprobación por chat. | [create_order.schema.json](08-checkout/create_order.schema.json) |

Both schemas reject additional properties. There is deliberately no `customer_id`, price, total, payment-card field or `confirmed: true` argument. Add `CHECKOUT_SECRET` and `CHECKOUT_PYTHON` to **main's inherited environment names**, alongside `APP_ENV`, `DATABASE_URL`, `DEMO_CUSTOMER_ID`. Do not put their values in the manifest. Keep the worker's existing timeout; these short local operations should complete well within it.

Add this import in `native/gas-delivery/handlers.mjs`:

```js
import { createOrderService } from './services/order-service.mjs';
```

After the existing `localActor` / customer service setup, create the service once:

```js
const orderService = createOrderService(pool, {
  secret: process.env.CHECKOUT_SECRET,
  python: process.env.CHECKOUT_PYTHON
});
```

Replace only the generated bodies of the two new handlers:

```js
async quote_order(args, call) {
  return orderService.quoteOrder(localActor, args, call);
},
async create_order(args, call) {
  return orderService.createOrder(localActor, args, call);
},
```

The supplied services are already in `native/gas-delivery/services/`. Keep the existing pool and close hook. Reload the source. In Inspector, discover seven tools and try:

```json
{"address_id":"address-a","items":[{"sku":"EX-ACERO-13","quantity":1}]}
```

Expect a new `quote.id`, `quote.digest`, wall-clock `quote.expiresAt`, subtotal **95000**, fee **15000**, total **110000**, UYU and `cash_on_delivery`. All amounts are integer centésimos. Quoting persists a quote but does not reduce stock. Two quotes have different UUIDs; do not assert fixed IDs or expiry timestamps.

## 3. Add named Forge cases

| Tool / case | Input variation | Expected assertion |
| --- | --- | --- |
| Quote / one exchange | Example above | `structuredContent.quote.totalMinor` equals `110000`; currency equals `UYU` |
| Quote / quantity two | `quantity: 2` | subtotal `190000`, total `205000` |
| Quote / another saved zone | `address_id: "address-a-zone-b"` | delivery fee `20000` |
| Quote / boundary | `address_id: "address-a-boundary"` | zone ID `zone-a` |
| Quote / foreign and unknown address value | `address_id: "address-b"`, then `address_id: "missing"` | `isError` true; `structuredContent.code` equals `ADDRESS_NOT_FOUND` in both |
| Quote / omitted address field | Remove `address_id` entirely | Input rejected before dispatch; expected validation path `/address_id` |
| Quote / outside | `address-a-outside` | `isError` true; code `OUTSIDE_SERVICE_AREA` |
| Quote / duplicate SKU | Two lines with the same SKU | `isError` true; code `INVALID_INPUT` |
| Quote / unknown SKU value | SKU `MISSING` | `isError` true; code `PRODUCT_UNAVAILABLE` |
| Quote / bad schema | Quantity zero, quantity 11, or extra `customer_id` / `totalMinor` | Input validation failure; handler must not run |
| Create / forged confirmation | A fresh quote ID, a new UUID key, token of 64 zeroes | `isError` true; code `CONFIRMATION_REQUIRED` |
| Create / fabricated boolean approval | Extra `confirmed: true` | Input validation failure; handler must not run |

Choose **MCP tool error** for business failures and assert `/structuredContent/code` (and the corresponding `/structuredContent/message`). For successful cases use JSON pointers such as `/structuredContent/quote/totalMinor`. A string containing the code somewhere is insufficient. For schema failures choose **Input rejected before dispatch** and replace **Expected validation path** with `/items/0/quantity`, `/customer_id`, `/totalMinor` or `/confirmed`, according to the case. These paths refer to invalid input, not the returned result. See [validation instructions](../testing.md#saving-validation-failures-in-forge). Inspector can render either kind in a red Tool Error box.

The omitted-field case is valid independently of the unknown-address value case. Successful quote IDs and expiry timestamps are dynamic. A successful `create_order` test needs a fresh quote; the automated integration suite supplies one each run.

Use the local checkout below for successful creation. Do not save a live confirmation token as a named case. `test:checkout` covers expiring quotes, changed prices, unapproved/disabled customers, foreign quotes, durable retries, concurrent duplicate confirmation, concurrent last-unit orders and rollback after an injected SQL failure.

## 4. Review and explicitly confirm through the local checkout

From a second terminal in the repository root:

```sh
npm run checkout -- --mcp-url http://localhost:5173/mcp --address address-a --item EX-ACERO-13:1
```

Repeat `--item SKU:quantity` for different products. Each quantity must be 1–10, with at most ten distinct lines. The command reads the server's current profile, quotes the basket, and shows customer, saved address, items, delivery fee, total, expiry and pay-on-delivery mode.

First enter anything other than the displayed `CONFIRMAR <quote UUID>`: expect **No se creó ningún pedido**. Run again and type that exact displayed phrase to approve the second quote. There is no `--yes` flag and new purchases require an interactive terminal. The application then signs customer + quote + quote digest + idempotency key. The model cannot manufacture this signature from tool arguments.

Before sending `create_order`, the command saves the authorized request under ignored `artifacts/checkout-<UUID>.json` and prints its retry command. A persistence failure prevents the write. Treat this file as a local approval credential; do not upload it, copy it into a prompt or commit it.

Expect an order such as `ORD-DEMO-0026`, tracking `SEG-DEMO-0026`, **UYU 1.100,00**, confirmed status and payment due. Sequence gaps are normal after rolled-back transactions. The sequence stops at 9999 instead of silently changing the demo ID contract.

Run the printed retry command using the same endpoint and server-selected customer:

```sh
npm run checkout -- --mcp-url http://localhost:5173/mcp --retry artifacts/checkout-REPLACE-WITH-UUID.json
```

Expect **Pedido recuperado**, the exact same order ID, and no second stock deduction. A worker restart does not lose idempotency. A successfully committed request remains recoverable after quote expiry; an expired quote that never created an order cannot create one. Do not start another basket to resolve a timeout: retry the saved request first. A different quote with the old key is rejected. An already-used quote with a new key is also rejected.

`QUOTE_CHANGED`, `QUOTE_EXPIRED` or `INSUFFICIENT_STOCK` means obtain a fresh quote and explicitly confirm it again. Stock, product activity, customer approval, ownership, geometry, delivery fee and stored prices are checked again at creation. There is no automatic substitution or charge.

## 5. Independently inspect the result

Use `get_order` in Inspector with the returned ID. Then inspect the database independently (this is not a hidden verification MCP tool):

```sh
docker compose exec db psql -U demo -d gas_delivery_demo
```

Replace the sample order ID with your actual result:

```sql
SELECT id, customer_id, address_id, status, total_minor, payment_status
FROM gas_demo.orders WHERE id='ORD-DEMO-0026';
SELECT * FROM gas_demo.order_items WHERE order_id='ORD-DEMO-0026';
SELECT * FROM gas_demo.order_events WHERE order_id='ORD-DEMO-0026';
SELECT * FROM gas_demo.inventory_reservations WHERE order_id='ORD-DEMO-0026';
SELECT available FROM gas_demo.inventory WHERE sku='EX-ACERO-13';
SELECT customer_id, idempotency_key, quote_id, order_id
FROM gas_demo.order_requests WHERE order_id='ORD-DEMO-0026';
```

For the first single-unit order on untouched fixtures: one item, one confirmed event, one reservation, stock 11, and one request record. Type `\q` to exit. Repeating the retry leaves all counts and stock unchanged. `npm run db:verify` checks order arithmetic and event consistency including new orders.

Order/event dates use the fixed `demoNow` so historical agent questions remain coherent. Quote expiry uses PostgreSQL wall-clock time, independent of `demoNow`. The workshop does not advance delivery status, collect payment, cancel/refund, or release reservations. Those are future workflows; do not simulate them by editing order status alone.

## 6. Checks, export and handoff

`npm run test:checkout` always uses disposable test data. The earlier MCP/agent/verifier/browser baselines expect the original seven owned orders and original catalog stock. Run those **before manual creation**, or deliberately reset your disposable demo when you want the original baseline back:

```sh
npm run db:reset -- --confirm=gas-delivery-demo-local
npm run db:coverage-fixtures
npm run test:mcp
npm run test:agent
npm run test:web
```

Reset destroys your quotes/orders/idempotency records and restores fixture stock; it is not a required completion step. Delete obsolete local retry files after a reset so they cannot be mistaken for recoverable requests. `db:seed` alone does not reset anything.

At the Workshop 8 milestone, keep the agent's five-tool allowlist, resource and prompt read-only. Workshop 9 updates the policy to version 2 and adds quotation only when the web starts with `--checkout`. The resource currently describes the chat's allowed capabilities. Direct local checkout is a separate explicitly confirmed client. It can create orders which chat can then read; chat must still say it cannot create them. We will update the capability policy and add an agent quote view plus UI confirmation together in the next increment. Model retries and prompt instructions must never be the approval mechanism.

For standalone export, include the entire `services/` directory, especially `order-service.mjs`, `checkout-auth.mjs` and `quote-coverage.py`, along with existing helpers. Install native requirements and set a new absolute `CHECKOUT_PYTHON` for the export's environment. Pass the same local secret to checkout and host via environment, never archive it. Repeat the quote/confirmation/retry flow against port 5174 using a fresh request for that endpoint.

Commit your Forge declarations, handler wiring and named assertions to this workshop branch. Share the commit SHA, sanitized quote/receipt results, test summaries and any Forge friction. Omit `.env` and retry files. After review, continue with the agent/UI confirmation flow, then dispatch simulation, mandatory JWT propagation and the disposable Terraform/AWS rehearsal.
