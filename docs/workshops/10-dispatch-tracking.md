# Workshop 10 — dispatch simulation and delivery tracking

Goal: create a fictitious order, assign a synthetic driver, move it through delivery, and view its own route through MCP and the Spanish map. This completes the local delivery journey before MCPack identity propagation and the Forge/MCPack security iteration.

You still author the new capability in Forge. This branch provides the service, simulation, migration, application and tests; it does **not** edit your saved tool declarations, handler binding or named cases. No AWS resources, additional API keys, map-provider accounts or new environment variables are required.

## 1. Update and migrate without resetting

Stop the web agent before updating. Commit your own Forge changes first if needed.

```sh
git fetch origin
git switch feat/dispatch-tracking
git pull --ff-only
npm ci --include=dev
npm ci --prefix gas-mcp-server/native/gas-delivery
uv sync --project agent --locked
npm run db:up
npm run db:migrate
npm run db:verify
npm run simulation -- status
```

The existing native `.venv` and requirements from Workshop 8 are reused. `CHECKOUT_PYTHON` still points to that interpreter; the simulation command uses it, or the standard native `.venv` path if it is not set. Keep your existing local `.env`, including the checkout secret. Forge inherits the same variables as in Workshop 8; there is no cross-repository environment-file change.

Migration 003 adds a paused simulation clock, three fictitious drivers and an assignment table. It preserves your purchases and all 25 historical fixture orders. `db:seed` is not required, and **do not reset the database** to try this workshop.

## 2. Author the tracking tool in Forge

Open your existing `gas-mcp-server` project and the `gas-delivery` native source. Reload source files to pick up the service and guidance changes. Create a tool with:

| Field | Value |
| --- | --- |
| Name / handler | `get_order_tracking` |
| Worker | `main` (existing Node worker) |
| Description | `Consulta el estado, la ruta y la posición simulada de un pedido del cliente actual. Acepta su número de pedido o seguimiento; no es GPS ni ETA real.` |
| Input schema | Copy [get_order_tracking.schema.json](10-dispatch/get_order_tracking.schema.json) |

Add this method inside the existing `tools` object in `handlers.mjs`, preserving your other bindings:

```js
async get_order_tracking(args, call) {
  return customerService.getOrderTracking(localActor, args, call);
},
```

The service is already implemented in `services/customer-service.mjs`. No extra imports or worker environment values are needed. Save, reload/restart the source, and make the tool available to the agent. There should now be **eight server tools**. The checkout+tracking model receives seven: five original reads, `quote_order`, and `get_order_tracking`. `create_order` remains exclusive to the application client.

The resource/prompt implementation is now policy version 3 with `simulatedTracking: true` and `liveGps: false`. Keep the existing resource URI and prompt declaration; inspect them after reloading. Simulation times are explicitly separate from real-time quote expiry.

### Named cases you can save immediately

Select `customer-a` as before. These cases do not depend on an expiring quote or a newly generated order number.

| Case | Arguments | Expected |
| --- | --- | --- |
| Own historical order | `{"reference":"ORD-DEMO-0025"}` | Success; `/structuredContent/orderId` = `ORD-DEMO-0025`, `/structuredContent/reason` = `historical`, `/structuredContent/delivery` = `null` |
| Same tracking number | `{"reference":"SEG-DEMO-0025"}` | Same own order and no simulated route |
| Foreign order | `{"reference":"ORD-DEMO-0002"}` | Tool error; `/structuredContent/code` = `ORDER_NOT_FOUND` |
| Foreign tracking number | `{"reference":"SEG-DEMO-0002"}` | Same controlled error |
| Unknown number | `{"reference":"ORD-DEMO-9999"}` | Same controlled error, unless you deliberately created that number |
| Missing reference | `{}` | Invalid input: `required` |
| Invalid format | `{"reference":"anything"}` | Invalid input: `pattern` |
| Forged customer | `{"reference":"ORD-DEMO-0025","customer_id":"customer-b"}` | Invalid input: `additionalProperties` |

Use Forge's invalid-input expectation for schema failures, and tool-error expectation plus the structured code for business failures. Do not expect structured business output from schema rejection. Dynamic assignment, concurrency and delivery tests below create fresh orders in a disposable schema.

## 3. Preflight and start the web agent

```sh
uv run --project agent --frozen python agent/main.py --check --tracking --mcp-url http://localhost:5173/mcp
uv run --project agent --frozen --env-file .env python agent/web.py --checkout --tracking --mcp-url http://localhost:5173/mcp --provider bedrock --model amazon.nova-lite-v1:0 --region us-east-1 --trace
```

The CLI preflight sees six read tools and invokes no model. The web has seven model tools because it also enables quotes. Default runs without `--tracking` keep the previous allowlist. Model inference remains paid only when you send a chat question; map polling never invokes the model.

Open `http://localhost:8080`. Prepare a one-unit 13 kg quote, review it and confirm with the existing button. Record the actual order/tracking number. **Ver entrega simulada** in the receipt opens its map in another tab, preserving the chat. **Mapa de seguimiento** also lets you enter an own order or tracking number.

Before advancing the simulator, an eligible new order says it is waiting for assignment. `ORD-DEMO-0025` remains historical, with its saved “En reparto” status and no fabricated route.

## 4. Advance the delivery as the local operator

Use a second terminal in the repository root:

```sh
npm run simulation -- step
npm run simulation -- status
```

Each step advances one simulated minute in one transaction. Eligible confirmed checkout orders are considered oldest first. The engine checks zone, vehicle capacity and existing reservations, excludes occupied drivers, then chooses the nearest available driver with a stable ID tie-break. A driver handles one active order at a time. Lucía starts with two minutes of synthetic background occupancy; Mateo covers both zones; Sofía covers zone B. Larger baskets may wait for a compatible vehicle.

For a newly assigned order, the next step starts “En reparto”; eight further minutes complete the fictitious route. Other orders or your prior workshop purchases can affect when it is assigned, so do not assert an exact driver or order number in a live named case.

The map polls every two seconds. It shows the geographic zone, a fictitious route, driver marker, progress and **scheduled simulation time**, never a real ETA. No street tiles or external services are loaded. The diagram is intentionally not a road map.

For automatic motion:

```sh
npm run simulation -- run
```

This runs one simulated minute every two wall seconds. While that terminal stays open, another terminal can control it:

```sh
npm run simulation -- pause
npm run simulation -- resume
```

Ctrl+C pauses and exits the runner. Starting `run` again resumes from the persisted tick, positions and assignments. `resume` only changes the paused flag; it does not launch a runner. A second runner is rejected. If the runner crashes, the map labels its last position stale after fifteen wall seconds without a heartbeat.

Ask the agent **“¿Dónde está mi pedido ORD-DEMO-XXXX?”** or use its `SEG-DEMO-XXXX` reference. Expect `get_order_tracking` and a grounded Spanish simulation summary. The agent cannot advance the clock or choose a driver.

When delivered, the map keeps that order's final position even if its driver serves someone else. Return to a fictitious depot is abstracted as two simulated minutes; another route never begins at another customer's door. Stock is not deducted again and payment remains `due`: this workshop does not simulate cash collection.

## 5. Rehearse boundaries and recovery

| Scenario | Expected |
| --- | --- |
| Poll map repeatedly | No model calls, no new order/event/stock mutation |
| Pause simulation | Clock and position stop; map clearly labels paused state |
| Stop/restart runner | The same delivery continues, without duplicate assignments/events |
| Reload map | Current persisted state is restored for that own order |
| Replay route button | Visual playback only; it does not rewind or complete an order |
| Foreign / nonexistent number | Same not-found error; previous coordinates disappear |
| Historical fixture order | Saved status, explicitly no route; no simulated driver invented |
| All compatible drivers busy | Order waits; no false arrival promise |
| Completed driver takes another order | Earlier tracking retains its own snapshot |
| Refresh chat history / get_order | Updated order status and recorded events agree with tracking |

`Pausar actualización del mapa` pauses browser polling only. `Reproducir ruta guardada` is visual replay only. These buttons never operate the simulator. Resetting chat also leaves orders and routes untouched. A full lab rewind is still the existing **destructive**, explicitly confirmed `db:reset`; it deletes purchases and should only be used intentionally for a fresh disposable rehearsal. Stop the simulator first, and do not reset with unresolved checkout authorizations.

For independent PgAdmin verification, substitute your actual order ID:

```sql
SELECT id, status, payment_status, updated_at FROM gas_demo.orders WHERE id='ORD-DEMO-0026';
SELECT * FROM gas_demo.order_events WHERE order_id='ORD-DEMO-0026' ORDER BY sequence;
SELECT order_id, driver_id, assigned_tick, arrival_tick, progress, completed
FROM gas_demo.delivery_assignments WHERE order_id='ORD-DEMO-0026';
SELECT * FROM gas_demo.inventory_reservations WHERE order_id='ORD-DEMO-0026';
SELECT available FROM gas_demo.inventory WHERE sku='EX-ACERO-13';
SELECT tick, paused, heartbeat_at FROM gas_demo.simulation_state;
```

## 6. Automated checks and independent export

```sh
npm run check
npm test
npm run db:verify
npm run test:mcp
npm run test:checkout
npm run test:agent
npm run test:web-checkout
npm run test:tracking
npm run test:tracking:browser
```

All listed MCP/agent integration suites use disposable seeded schemas, including the older `test:mcp` and `test:agent` baselines. You can run them after purchases and delivery simulation; no workshop reset is needed. Tracking tests use no paid inference. Before your binding exists they inject the documented binding **only into a temporary copy**, so passing CI is not a substitute for your Forge authoring/Inspector rehearsal. Once you save it, tests use your declaration and handler. Browser checks use installed Chrome; CI retains screenshots. Existing order counts in your live workshop database may exceed the original 25 after purchases.

Export through Forge with helper/peripheral files included. Keep `services/customer-service.mjs`, the checkout service dependencies, `guidance.mjs`, Python coverage files and requirements. Do not export `.env`, journals, virtual environments, operator test helpers or credentials. The Python operator is a repository CLI, not a registered MCP tool; `services/dispatch.py` is not required in the serving artifact. Migrations and the operator stay in this demo repository.

Install/run the extracted server on `localhost:5174` as in Workshop 6. Stop Forge, point the web agent and tracking preflight at `http://localhost:5174/mcp`, create/confirm a fresh order, advance the repository's operator and verify the independent map. Both operator and exported server use the same local database. Record the archive hash, source commit, Forge/MCPack versions and actual order ID. Never include checkout signatures, secrets or journal files in the shared transcript.

Commit your Forge declaration/binding and named cases to this feature branch. Share the command results, one assigned/moving/delivered example, and the independent-export outcome. After review, merge this workshop and move to MCPack trusted identity plus the tracked Forge/MCPack security work; no public endpoint is introduced here.
