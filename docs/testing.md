# Verification

## Foundation checks

`npm run check` validates JSON, JavaScript syntax and fixture relationships. `npm test` checks fixed-clock history, monetary/ownership facts, invalid fixture mutations, development configuration restrictions and SQL literal handling.

The PostgreSQL checks are separate:

```sh
npm run db:migrate
npm run db:seed
npm run db:verify
npm run db:test
```

`db:verify` checks persisted rows independently of generator return values. `db:test` attempts invalid stock, quantities, money, cross-customer address assignment and duplicate tracking numbers; it also checks scoped lookups. Changes roll back. These are database checks, not proof of JWT authorization or MCP protocol behavior.

The CI workflow runs the documented Docker/Compose path on PostgreSQL 17, then reapplies migrations and seed after modifying stock to prove user work is preserved. It exercises the explicit reset and verifies original stock returns. It deletes only its disposable CI volume at the end.

## Workshop checks

Diego has saved 30 cases for the five tools in `gas-mcp-server/forge.cases.json` and reported successful execution in Forge and Inspector. Review replayed all 30 inputs against standalone MCPack: 16 successful snapshots matched, six business-error modes matched, and eight invalid inputs were rejected. That replay does not run Forge's named-case runner or verify its validation-pointer matching. All six business-error cases now assert exact codes/messages; see the follow-up below. Foundation CI alone would not establish workshop completion.

## Later verification

- MCP discovery/calls, resource reads and prompt retrieval through Forge and standalone export.
- Independent database assertions for writes, stock races and uncertain outcomes.
- Node/Python identity isolation and direct-client bypass tests.
- Agent evaluations for Spanish tool use and evidence-grounded responses.
- Export portability with Forge stopped; AWS TLS/JWT/restart/load/cost and teardown evidence.

Never treat a tool's success string or an LLM's self-reported pass as the only persistence oracle.

## Saving validation failures in Forge

Forge's [named test cases guide](https://github.com/ModernSoftware/modern-mcp-forge/blob/v0.10.0/docs/named-test-cases.md) documents the three outcomes and gives a `/quantity` example. It does not provide a complete walkthrough for enum/extra-property failures. The first catalog workshop also omitted the exact paths; this section fills that gap.

1. Open `list_products` → **Test** → **Edit as JSON**. Enter valid JSON with invalid tool arguments, such as `{"category":"industrial"}`. A locally rejected draft need not run successfully before saving a case.
2. Select **Save as case**. Check **Saved arguments (JSON)** still contains that input.
3. Set **Expected outcome** to **Input rejected before dispatch**.
4. Replace **Expected validation path** with `/category`. This field may still contain a result path such as `/structuredContent` from a previous successful call; it is not automatically derived from the current validation error.
5. Save and run the named case. A pass means Forge detected an input-schema error at that exact path; the handler was not called.

| Input/problem | Expected outcome | Expected validation path |
| --- | --- | --- |
| `{"category":"industrial"}` | Input rejected before dispatch | `/category` |
| `{"customer_id":"customer-b"}` | Input rejected before dispatch | `/customer_id` |
| `{"category":"filled_cylinder","customer_id":"customer-b"}` | Input rejected before dispatch | `/customer_id` |
| Missing required `address_id` in Workshop 2 | Input rejected before dispatch | `/address_id` |
| Invalid nested `items[0].quantity` in a future schema | Input rejected before dispatch | `/items/0/quantity` |

These are **input** pointers, so do not prefix them with `/properties`, `/arguments` or `/structuredContent`. Missing required and unexpected properties use the property's own path. Array indexes start at zero. A property containing `/` escapes it as `~1`; `~` becomes `~0`. An error applying to the whole input uses an empty path, not `/`. Use one intentional error per case to make the expectation clear.

By contrast, **Successful tool result** and **MCP tool error** assertions address the **returned MCP result**, for example `/structuredContent/count` or `/structuredContent/code`. An owned-address lookup that returns `isError: true` is a tool-error case, not an invalid-input case. Transport failures do not count as successful expected tool errors.

Diego's four successful catalog snapshots and two invalid-input cases are correct for the baseline seed. The snapshots include inventory, so later order writes can legitimately make them fail. Before the order workshop, edit those cases in Forge to assert stable fields (count, currency, SKU and price) rather than all stock values. Preserve case IDs and schema hashes through the UI.

## Standalone mixed-language MCP check

Run `npm run test:mcp` after the setup below. The launcher checks the Node version, root development dependencies, the native Node dependency and Python imports before starting MCPack. It then uses the official MCP client to call the committed Node and Python bindings over stdio.

The integration tests cover resource/prompt discovery, URI/MIME consistency, rendered question text and prompt validation, plus catalog discovery/queries, Python inside/outside/boundary coverage, profile and fixed clock, all seven owned orders across pages, explicit limits (including Diego's two extra cases), historical line prices/events, exact missing/foreign business errors, and invalid-argument protocol errors. Separate customer-b/c/e processes verify foreign-address/order rejection and pending/disabled read policies. Test actors are explicit per process; no `.env` or running Forge session is changed. These are fixed local identities, not JWT concurrency tests.

The checked-in manifest keeps Diego's Windows interpreter setting. Tests create a temporary pack copy and a randomly named SQL schema, apply all migrations, and seed the original scenario plus coverage addresses. Only SQL schema references and Python worker executables vary; the actual tool declarations, input schemas and handler bindings are preserved. Cleanup removes that copy and schema. Workshop orders, stock and dispatch state in `gas_demo` are untouched. A regression creates an order in a second isolated pack and verifies both data sets remain independent. `MCP_TEST_PYTHON` can explicitly select another test interpreter (relative paths resolve from the repository root). This does not establish deployment-export portability.

CI installs the native Python environment, adds the optional coverage addresses **before** the MCP calls, and runs the tests on Linux. The local Windows commands below match the same source layout. This is separate from Forge's named-case runner and HTTP transport; Inspector supplies that manual evidence. No model calls occur.

## Setup and troubleshooting

Use **Node 22.17 or newer**. The submitted log showed 22.15.0; that is below the declared minimum, although it is not the cause of `ERR_MODULE_NOT_FOUND`. Check `node --version` in the terminal you actually use after upgrading.

From the **repository root**, after pulling changes:

```sh
npm ci --include=dev
npm ci --prefix gas-mcp-server/native/gas-delivery
npm run db:up
npm run db:migrate
npm run db:seed
npm run db:coverage-fixtures
```

The two npm installs have different roles: root development packages contain the MCP test client/runtime; the native source's package contains `pg`. Installing dependencies in the native source or in Forge does not install the root test client. `--include=dev` also handles environments configured to omit development dependencies.

If Workshop 2 already works in Forge, reuse that native `.venv`. Otherwise, from the native source directory, create it with `uv venv --python 3.12 .venv`, then install the committed requirements into it. Git Bash on Windows:

```sh
uv pip install --python .venv/Scripts/python.exe -r requirements.txt
./.venv/Scripts/python.exe -m py_compile coverage.py
```

PowerShell: `& .\.venv\Scripts\python.exe -m py_compile coverage.py`. macOS/Linux:

```sh
uv pip install --python .venv/bin/python -r requirements.txt
./.venv/bin/python -m py_compile coverage.py
```

`uv -m py_compile ...` is not a Python invocation; `uv` requires a subcommand. Calling the environment's interpreter directly avoids ambiguity. `python -m py_compile coverage.py` is valid too, but may use a different interpreter. Compilation checks syntax; it does not import psycopg/Shapely or test database behavior.

Return to the **repository root** and run:

```sh
npm run check
npm test
npm run db:verify
npm run test:mcp
```

`ERR_MODULE_NOT_FOUND` for `@modelcontextprotocol/sdk` occurs before any tool call: repeat root `npm ci --include=dev`. A missing interpreter/import error requires installing the Python environment. Missing coverage-address errors require `db:coverage-fixtures`; do not reset the database to fix dependencies. After an intentional reset, reapply those optional fixtures.

## Reading Inspector error panels

The red **Tool Error** heading is a presentation label, not a substitute for checking the actual response.

| Request while customer-a is configured | Expected behavior | Forge named-case expectation |
| --- | --- | --- |
| `address-b` or `address-unknown` | The Python handler returns `isError: true`, structured code `ADDRESS_NOT_FOUND` and the same Spanish message | MCP tool error; assert `/structuredContent/code` |
| Extra `customer_id` property | Input-schema rejection before the Python handler; wording may differ by client/server transport | Input rejected before dispatch; validation path `/customer_id` |
| `address-a-outside` | Normal result with `serviceable: false`; this is a valid coverage answer | Successful tool result; assert coverage/reason |

Inspector does not run Forge's saved expectations. Forge's invalid-input case validates locally; direct MCPack calls currently reject these inputs with protocol error `-32602` and `mcpackCode: INVALID_ARGUMENTS`. Do not expect the same wording or a business `code` field for every transport's schema rejection.

The two saved cases **address-b** and **address-unknown** now contain exact error assertions. For reference, their **Expected fields (JSON)** are:

```json
[
  {"path":"/structuredContent/code","value":"ADDRESS_NOT_FOUND"},
  {"path":"/structuredContent/message","value":"No se encontró esa dirección entre tus direcciones guardadas."}
]
```

Save through Forge, rerun both, and commit `forge.cases.json`. Their IDs/schema hashes need no manual edit. The integration test already asserts these exact business values independently.

## Workshop 3 review follow-up

The `services/customer-service.mjs` move and its relative import are correct. Keep this layout for domain services. Both extra pagination cases are useful: `limit: 3` ends at `ORD-DEMO-0017`, while cursor `ORD-DEMO-0009` with `limit: 1` returns only `ORD-DEMO-0005` and uses that order as the next cursor.

The review found six cases with **MCP tool error** and `fields: []`, which could pass for the wrong business error. All six are now strengthened: Diego updated the four cursor/order cases in Workshop 4, and the review completed the two older address cases. Their assertions use `/structuredContent/code` and `/structuredContent/message` using these values:

| Tool / saved cases | Code | Message |
| --- | --- | --- |
| `check_serviceability`: `address-b`, `address-unknown` | `ADDRESS_NOT_FOUND` | `No se encontró esa dirección entre tus direcciones guardadas.` |
| `list_my_orders`: `list-my-orders-invalid-cursor-1`, `list-my-orders-invalid-cursor-2` | `INVALID_CURSOR` | `La página solicitada no está disponible para tus pedidos.` |
| `get_order`: `get-order-foreign-order-1`, `get-order-foreign-order-2` | `ORDER_NOT_FOUND` | `No se encontró ese pedido entre tus pedidos.` |

For each of the two cursor cases, paste:

```json
[
  {"path":"/structuredContent/code","value":"INVALID_CURSOR"},
  {"path":"/structuredContent/message","value":"La página solicitada no está disponible para tus pedidos."}
]
```

For each of the two order cases, paste:

```json
[
  {"path":"/structuredContent/code","value":"ORDER_NOT_FOUND"},
  {"path":"/structuredContent/message","value":"No se encontró ese pedido entre tus pedidos."}
]
```

The address JSON is in the preceding section. Save/rerun through Forge and commit its case file; do not manually rewrite IDs or schema hashes. The unchanged response for a foreign ID and an unknown ID avoids disclosing another customer's records.

Full successful-result snapshots match the current seed, including the optional coverage addresses. They are valid baseline checks. Before adding writes or more addresses, prefer focused stable fields as described in Workshop 3 so intentional state changes do not break unrelated cases.

## Strands CLI checks

Install the isolated agent environment with `uv sync --project agent --locked`, then run `npm run test:agent`. The launcher checks local configuration, prepares the same disposable seeded pack/schema as `test:mcp`, and starts the real native pack on an ephemeral loopback HTTP port. It selects customer-a in its own process and cleans up the host, pack copy and schema afterward. `test:web` uses this setup too; both commands can run after manual purchases without resetting workshop data.

The combined agent/API suite includes the read-only regression checks and durable-checkout unit checks. Separate browser and isolated checkout scenarios are skipped by this command and run using their dedicated scripts. It verifies model-free preflight, explicit resource/prompt injection, all five Node/Python tools and historical DB values, foreign-order errors, execution budgets, reset, customer-change rejection, URL restrictions, provider timeout configuration and recovery. Regression models deliberately emit the observed wrong totals, UTC times, invented ETA/address and premature history completion; assertions inspect the final user-visible facts instead of accepting those model strings. Additional cases cover thinking-block filtering of tool labels, integer currency formatting, Windows-compatible time-zone data, repeated/malformed cursors, cancellation during continuation and diagnostics without private values. CI runs this path after MCP tests and before changing fixture stock. No provider model is invoked; this is not evidence of live-model reasoning quality.

The November 22 UI rehearsal adds regressions for history followed by a contradictory no-tool active-order reply, fresh root reads within the shared budget, active/terminal/unknown statuses, incomplete-history absence claims, repeated third-party authorization/existence requests, a misleading own-profile read, and equivalent HTTP-session output. No-tool prose is replaced by controlled replies for all questions; the narrow Spanish active-order selector is only a view/recovery convenience, not the privacy boundary.

[Workshop 5](workshops/05-strands-agent.md) supplies the separate Windows/Forge/live-model rehearsal. Use `--check` against the running Forge endpoint first, then explicitly select a provider/model and evaluate the Spanish questions. The committed dependency lock is part of the reproducible test setup.

## Independent endpoint acceptance

`uv run --project agent --frozen python agent/verify.py --mcp-url http://localhost:5173/mcp` verifies the real baseline scenario without model inference or database writes. Change the URL to the independent exported host for [Workshop 6](workshops/06-standalone-export.md). An optional `--report artifacts/export-standalone.json` writes a new sanitized JSON report and refuses to overwrite existing evidence.

The verifier checks all five tools, the resource and prompt, seven owned orders through pagination, historical prices, Python coverage, foreign-record rejection and invalid-input rejection. It requires server-configured customer-a. Its integration test runs against the source pack over MCP HTTP; that test does not prove that an actual Forge archive contains the imported helper. Only the manual export/extraction/Forge-stopped rehearsal establishes that boundary.

## Spanish web checks

`npm run test:agent` also exercises the HTTP app with real MCP tools and scripted Strands models: no-model page opening, complete history, per-browser isolation/reset, server-selected identity, Host/Origin/CSRF and body bounds, expiry/capacity, overlapping requests and redacted provider failure/recovery. Browser requests use Starlette's ASGI test client.

`npm run test:web` runs the separate Chrome/Chromium scenario over real HTTP, the same MCP server and PostgreSQL. It verifies the iframe and full page, seven-order continuation, literal untrusted text, reset, reload, session isolation and mobile overflow. Set `CHROME_BIN` if automatic browser discovery fails. CI stores synthetic desktop/mobile screenshots. No test invokes a paid model; live Nova behavior remains a manual workshop check.

Browser actions have bounded waits and named progress messages. Chat requests must return HTTP 200, and the Escape test waits for the parent to process the iframe's asynchronous close message. CI performs three fresh runs (all must pass), retaining separate screenshots per run; a failure also saves the failing stage, screenshot and a Playwright trace of the scripted synthetic session. The outer 90-second watchdog remains a final bound, not the first indication of which action failed.

## Workshop 8 write checks

`npm run test:checkout` creates a randomly named isolated schema, applies migrations/fixtures there, and exercises supplied write services via test-only MCP bindings. It independently queries SQL to check amounts, ownership, items, events, reservations and request records; races duplicate confirmations and last-unit orders; retries across a worker restart; and injects a database failure after stock deduction to verify rollback. It drops only its own schema and does not consume the interactive fixture's stock. CI runs this without a model or cloud resources.

`npm test` also verifies the trusted local checkout's confirmation/save/send ordering and saved-request recovery. These tests do not establish that manually authored Forge bindings are correct; complete [Workshop 8](workshops/08-quote-order.md) in Inspector and the local checkout. `test:mcp`, `test:agent` and `test:web` now seed their own isolated schemas, so interactive writes do not affect their seven-order/stock assertions. No workshop reset is needed. The separately invoked `agent/verify.py` remains a strict, read-only acceptance check of the original seven-order scenario on the endpoint you select; it does not create isolated data or validate an arbitrary post-checkout history.


## Workshop 9 web checkout checks

`npm run test:web-checkout` starts the actual authored seven-tool pack against a randomly named schema, replays all 39 Forge cases (result fields and invalid-input codes), and exercises Strands → HTTP review → explicit confirmation → real MCP → PostgreSQL. Only SQL schema names and the native Python executable differ in the temporary source copy. It does not execute Forge's UI validation-pointer logic. Dynamic quotes avoid committed UUIDs/tokens.

The suite checks no order before a button press (including a chat “sí”), six model tools without `create_order`, unchanged trusted totals, foreign-session/CSRF/origin/body rejection, stale/reset cards, expiry, lost-response recovery after application restart, and SQL item/event/reservation/request/stock invariants. These assertions run against disposable data and preserve the interactive demo. An ordinary test-only SQL helper lives outside the exported source; there are no hidden verification tools exposed over MCP.

`npm run test:web-checkout:browser` uses the same isolated setup and real Chrome: embedded quote card, chat non-approval, mobile review, explicit button, persisted receipt after reload, separate browser and discard. CI retains screenshots alongside the existing read-only UI evidence. No model provider is called. See [Workshop 9](workshops/09-agent-checkout.md) for the separate live Nova rehearsal and recovery limitations.

## Workshop 10 dispatch and tracking

`npm run test:tracking` uses the same disposable-schema harness as checkout, replays saved Forge cases, and tests the actual Python dispatch engine and Node tracking service through MCP. Before the new binding has been authored, the harness supplies the documented binding **only in its temporary copy**; this is not proof of a saved Forge declaration. Once authored, the actual binding is retained and tested. No stock or orders in the workshop schema are modified by the test suite.

Coverage includes a persisted multi-process lifecycle, competing ticks, driver occupancy/zone/capacity, required stock reservations, transaction rollback, paused/stale state, foreign and nonexistent references, forged identity, session/CSRF checks, actor changes and Strands' read-only tracking allowlist. Old seed history stays intact. The separate `npm run test:tracking:browser` runs real Chrome with a scripted model and real MCP: changing map coordinates, visual replay, completion/reload, mobile width, foreign-order rejection and historical fallback. The test asserts zero model requests and zero third-party network requests. CI retains tracking screenshots. Windows uses the same installed Chrome discovery as Workshops 7–9.

Local rehearsal and the final exported package remain separate acceptance steps; see [Workshop 10](workshops/10-dispatch-tracking.md).

## Workshop 10 follow-up: tests after interactive orders

The December 5 rehearsal had 27 total orders, nine owned orders and stock 10. Dispatch/API/browser checks passed, while older read tests still expected seven owned orders and stock 12. That was a test-setup limitation, not evidence of missing or duplicate deliveries. The shared isolated-pack setup now removes that dependency. Pull the branch and rerun `npm run test:mcp`, `npm run test:agent` and `npm run db:verify`; do not reset the database to make these checks pass.

The verifier test now checks the exit code before decoding its report, so a verification failure cannot masquerade as a JSON parsing problem. Expected skips in `test:agent` belong to the dedicated checkout/tracking/browser commands.


## Workshop 11 — authenticated customer identity

Run `npm run test:identity` with the local database and both Python environments installed. It creates its own signed-token issuer, MCP server and isolated schema, independent of your running Forge instance. It covers concurrent customer isolation across Node/Python, identity/mapping rejections, resources/prompts, checkout persistence/idempotency, token renewal and the Strands/web application. No model inference or AWS request occurs. Earlier automated suites explicitly use local identity mode and preserve interactive data.

Follow [Workshop 11](workshops/11-jwt-identity.md) for the real Forge, Cognito and exported-pack acceptance run. Built-in Forge tests are anonymous; an expected identity rejection there is not a failed JWT login. Never commit short-lived tokens, client credentials or confirmation signatures as test fixtures.

## Workshop 12 — browser customer login

`npm run test:login` runs the actual web login handler against a synthetic RSA-signed authorization server and the gas pack protected by MCPack's `cognito-access` validator. It uses isolated SQL data and a scripted Strands model. Coverage includes state/browser binding, PKCE, replay, nonce and signed claims, anonymous/unbound rejection, separate customer sessions, positive Ana/Comercio quote/confirmation/tracking, cross-customer denial, refresh serialization and subject pinning, logout/expiry and fresh-login checkout recovery after restart. The launcher independently verifies the two persisted orders and inventory decrement. It does not create Cognito users, spend inference credits or alter interactive orders.

`npm run test:login:browser` runs Chrome/Chromium through the sign-in redirects and embedded widget in desktop/mobile contexts. It verifies two users on one web process, HttpOnly login cookies, absence of OAuth tokens in app responses/browser storage and independent logout. The test-only issuer is not exported with the native pack. CI runs both commands; the manual Cognito and standalone-export acceptance steps are in [Workshop 12](workshops/12-browser-login.md).
