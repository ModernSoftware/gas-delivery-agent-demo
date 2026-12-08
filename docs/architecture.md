# Architecture and boundaries

## Implemented now

Node standard-library scripts manage PostgreSQL 17 through Docker Compose on loopback. The database stores five synthetic customers, five base addresses (eight after the optional coverage fixtures), two rectangular demonstration zones, five products, current available stock and 25 orders with items/events. One Forge-authored native source exposes eight tools, a JSON policy resource and a Spanish prompt through MCP.

The fixture generator creates stable historical records from one fixed clock. Database constraints catch malformed money, quantities, foreign keys and address/customer mismatches. Customer services scope reads to an explicit actor and preserve historical prices/address snapshots. Transactional orders, idempotent confirmation and optional JWT-derived identity are implemented for the local lab. The local selector and database constraints do not secure a public service.

## Local agent flow

```mermaid
flowchart TD
  U["Spanish CLI or web chat"] --> A["Local Strands agent"]
  A --> M["Chosen model provider"]
  A --> F["Forge or standalone MCPack"]
  F --> N["Node catalog and history"]
  F --> P["Python coverage"]
  F --> G["Node policy and prompt"]
  N --> D["Local PostgreSQL"]
  P --> D
```

Forge remains a trusted local authoring/testing workbench. Its Node/Python native workers run application code. Node provides catalog/customer history and guidance; Python checks coverage. Checkout is fictitious and application-confirmed. Workshop 10 adds a separate Python operator for dispatch and a Node tracking read; its schedule is simulated, never a real ETA. All helpers stay within one native source so it can be exported.

The CLI explicitly reads `mcpack://gas-delivery/demo_policy` and retrieves `gas_delivery_assistant(question)`; registering tools alone does not provide that content. It exposes an exact read-only tool allowlist to Strands, bounds execution and keeps each conversation in its own process memory. The CLI has a model-free connection check and a model-free scenario verifier. Live inference requires explicit provider/model selection; hosted inference can cost money without hosting the agent in AWS. The Spanish website reuses the same Conversation class through a local Python backend.

`presentation.py` renders only this question's successful structured MCP results, plus allowlisted business-error messages. These standard fact views replace model-authored factual prose: they preserve historical line prices and payment status, use integer money formatting and IANA time-zone conversion, and never infer an ETA or permission to write. Personal results explicitly name the server-selected customer, so a profile read cannot be presented as proof of someone else's registration. `answer_policy.py` supplies fixed greetings/guidance when no tool evidence exists; unrestricted model text is never the fallback. The provider's original conversation remains intact. This is a deliberately constrained presentation layer, not a general verifier of arbitrary model claims; tool choice and conversational usefulness still need live evaluation.

For explicit Spanish questions about own orders in progress, a small presentation selector requests a fresh first history page when the model omitted it, then reuses the normal bounded pagination. It recognizes phrases such as `tengo algún pedido en curso` and `mis pedidos activos`; it does not establish identity or permission. Every read is still scoped by the MCP server, and unfamiliar wording with no tool result gets the safe fallback. Confirmed, assigned and out-for-delivery states are active; delivered/cancelled are terminal. An empty active set is called complete only after a complete root-based history with recognized statuses. Partial/cursor-only history or unknown statuses never establish absence. This recovery does not add an extra model inference call or change the MCP contracts.

`history.py` follows the returned `nextCursor` chain after the model finishes, reusing pages already fetched during this question. All continuation calls count against the same eight-call cap and use the same cancellation signal/deadline. It stops on duplicate IDs, malformed/cyclic pages or errors and clearly marks partial history. The CLI displays the bounded remainder of a history chain even if the model requested a small page; `limit` still means page size at the unchanged MCP endpoint. A supplied starting cursor is labeled as history from that page, never as the whole account.

`diagnostics.py` emits fixed categories and JSON Schema rule names. Arguments, offending values, arbitrary business codes and raw exceptions never enter the trace. A category inferred from invalid input does not establish whether Forge reached the worker. Application history continuations are labeled separately from model-requested calls.

Automated agent tests run the same native source through standalone MCPack over loopback HTTP with a scripted model driving the real Strands loop. This establishes protocol/context/tool behavior, not live-model quality or portability of an actual Forge export.

In anonymous local mode the customer is selected by `DEMO_CUSTOMER_ID` in development configuration and loaded when workers start. Switching profiles requires reload; never implement a mutable global 'current user' that changes between overlapping calls. Public tool arguments do not establish identity.

In JWT mode, Forge 0.11.0 or standalone MCPack 0.10.0 validates each request and supplies a trusted principal to Node and Python. The handlers resolve an enabled `(issuer, subject)` binding in `customer_identities`, optionally pinned to a client ID, on each call. They never fall back to the fixture customer. The agent's application layer obtains and renews tokens; its model and browser never receive credentials. See [ADR 002](decisions/002-jwt-machine-identity.md) and [Workshop 11](workshops/11-jwt-identity.md).

## Disposable AWS deployment (Workshop 13)

The actual Forge native export becomes a Node/Python container. The preparer adapts only the Python executable, records export/image provenance, and bundles images in private S3. Terraform provisions one t3.small EC2 host, encrypted disposable disk, Elastic IP, an A record in an existing public Route 53 zone, and SSM administration. Caddy terminates public HTTPS; MCPack and PostgreSQL have no published host ports. The Strands UI remains local and calls the authenticated HTTPS MCP endpoint using per-session Cognito user tokens. Model inference remains local UI → Bedrock.

The explicit `APP_ENV=aws-demo` native runtime requires JWT mode and the private `db:5432/gas_delivery_demo` service with generated credentials. It never uses `DEMO_CUSTOMER_ID`. Existing local DB/reset/identity commands retain their loopback guards. A separate container operator binds users and advances dispatch; these operations are not MCP tools. An SSM SecureString supplies runtime secrets outside Terraform state and the image. The local UI receives the same checkout secret through an ignored file, not through model context.

Restart preserves database/certificate volumes and checksum-checked seeding preserves existing orders. Instance replacement/destroy deletes the synthetic cloud data. A stop timer limits unattended compute, but teardown must also remove disk/IP/S3 and the externally created secret. This is a single-host lab with no HA promise. The [AWS rehearsal evidence](evidence/2026-12-08-aws-rehearsal.md) records successful remote order/tracking and customer isolation on a repaired deployment, fresh-container CI, completed Terraform teardown and the separate secret-deletion command, and the remaining unpatched AWS repetition. Public UI hosting and cross-origin embedding are separate work.

## Spanish web boundary

`agent/web.py` serves a buildless provider landing page, an iframe-compatible `/chat` and same-origin JSON endpoints. Browser requests carry a session cookie and CSRF header, never a model credential, MCP URL or customer ID. The backend shares the local MCP transport but gives each browser session its own Strands Conversation/model instance and transcript. Synchronous agent work runs off the HTTP event loop, with per-session exclusion and a two-question global concurrency cap. Sessions/history are bounded and ephemeral.

The web listener is fixed to localhost. Host/Origin checks, same-origin framing, request-size limits and plain-text answer rendering constrain this local lab; they are not authentication. Without `--login-config`, all browser sessions in one web process act as its configured machine customer in JWT mode, or the fixed fixture customer in local mode. That earlier mode requires a restart to change customer.

With `--login-config`, `browser_login.py` owns a separate MCP/Strands/checkout/tracking bundle for each authenticated browser session. `browser_oauth.py` validates authorization-code/PKCE tokens from configured Cognito endpoints and attaches resource-bound user access tokens to MCP calls, with serialized refresh pinned to the same subject. No process-wide machine credential is used in this mode. MCPack's `cognito-access` profile independently verifies the user access token and supplies the principal for the existing database mapping. The browser receives only an opaque HttpOnly session cookie and CSRF token. See [ADR 003](decisions/003-browser-user-identity.md) and [Workshop 12](workshops/12-browser-login.md). Public HTTPS deployment and cross-origin embedding still require a separate deployment design.


## Optional local web checkout (Workshop 9)

`agent/web.py --checkout` exposes `quote_order` alongside the five read tools to Strands. A separate application MCP client invokes `create_order` only after the same-origin, CSRF-protected confirmation route receives the current session's opaque review ID. Neither browser nor model supplies identity, money, retry keys or signatures. Structured quotes and receipts determine visible Spanish output.

Before mutation, `agent/checkout.py` commits a signed request to ignored local SQLite storage. Unknown outcomes retain that request and block replacement/reset; explicit recovery reuses it, including after backend restart with the same browser cookie, customer, endpoint and journal. PostgreSQL idempotency remains authoritative. A later recovery error cannot prove that an earlier lost response did not commit, so it does not release the unresolved guard. This is a local lab capability boundary, not authentication for public deployment. Default CLI/web remain read-only; policy version 3 describes available server capabilities, optional simulated tracking and application-only confirmation.

## Local dispatch and tracking (Workshop 10)

`npm run simulation -- step|run|pause|resume|status` runs a Python operator process. It is not an MCP capability or HTTP mutation endpoint. The engine serializes each tick on a PostgreSQL row lock, locks orders/drivers, and uses a unique active-driver constraint. Orders become eligible only after a real local checkout created their request and matching inventory reservations. Assignment filters by zone/capacity/occupancy, then uses stable proximity/ID ranking. Three synthetic drivers include initial background occupancy; one active order per driver keeps routes private. Delivery does not deduct stock again, collect cash, or release a paid/refundable balance.

The simulation clock is `demoNow + tick minutes`; `demoNow` stays fixed for historical fixtures and order creation. A run advances one simulated minute every two wall seconds; quotes still expire against real time. Only new checkout orders advance. All 25 seed orders remain unchanged, including the historical active order. At completion a driver's two-minute return to its fictitious depot is abstracted. A new route starts there, never at another customer's address.

The manually authored Node `get_order_tracking` binding uses the existing actor-scoped customer service. It returns only the requested customer's order and that assignment's stored route/position, including after completion. `--tracking` explicitly adds it to the Strands allowlist. Simulation, dispatch and order creation are never model tools.

The separate Spanish `/tracking` page polls a session/CSRF-protected POST route through a private read client, with concurrency/rate limits and fresh identity checks. No inference occurs during polling. It draws a geographic diagram of the fixture zone and synthetic route locally; no street-map provider, tile network, GPS or traffic API is involved. Paused/stale states and the simulated schedule are explicit. Visual replay changes only the marker, and errors hide the previous map. Resetting chat does not reset delivery; stopping the operator preserves its PostgreSQL checkpoint. A full reset uses the existing deliberately confirmed disposable database reset.
