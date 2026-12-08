# Gas Delivery Agent Demo

A Spanish-language, local-first lab demonstrating **Modern MCP Forge → MCPack → Strands Agents → Terraform/AWS**. Working fictional provider: **Gas a Casa — Demo**.

**Current stage: Workshop 13 — remote order/tracking and customer isolation demonstrated; teardown recorded; a fresh unpatched AWS rehearsal remains before publication.** Eight Forge-authored Node/Python tools cover products, owned history, quotation, explicit order confirmation and simulated delivery tracking. MCPack **0.10.0** and Forge **0.11.0** supply JWT validation and trusted identity; the demo maps that identity to a customer in PostgreSQL. [Live local Cognito identity/ownership checks passed](docs/evidence/workshop-12-browser-login-rehearsal.md). [Workshop 13](docs/workshops/13-aws-rehearsal.md) packages a real Forge export for one temporary AWS host while the UI stays local. The [AWS rehearsal record](docs/evidence/2026-12-08-aws-rehearsal.md) separates the demonstrated behavior, source fixes and clean CI builds from remaining live evidence. No AWS apply runs automatically. The [article draft and publication plan](docs/publication/README.md) tell the development story while the final reproducibility check remains open.

Diego creates the Forge project, declares each tool and wires/tests its handler. Supporting code and infrastructure arrive incrementally through pull requests. His Forge-generated project, native manifest, Node/Python workers and named cases are committed under `gas-mcp-server/`.

## Start here

Prerequisites: Git, **Node 22.17+**, Docker Desktop using Linux containers (Windows/macOS) or Docker Engine + the Compose plugin (Linux). Start Docker before running the commands. PostgreSQL need not be installed on the host. Forge is installed separately; use Forge 0.11.0 for the JWT workshop. Earlier anonymous workshops remain supported.

Clone the merged foundation:

```sh
git clone https://github.com/ModernSoftware/gas-delivery-agent-demo.git
cd gas-delivery-agent-demo
```

Workshops 1–12 are merged and accepted. Existing contributors can continue with [Workshop 13](docs/workshops/13-aws-rehearsal.md), revisit [Workshop 12](docs/workshops/12-browser-login.md) for human login, or retain the separate [Workshop 11](docs/workshops/11-jwt-identity.md) machine lab. For a new checkout only, create the local environment in Git Bash, macOS or Linux:

```sh
cp .env.example .env
```

In PowerShell, use `Copy-Item .env.example .env`. Then, in either shell:

```sh
npm ci --include=dev
npm run check
npm test
npm run db:up
npm run db:migrate
npm run db:seed
npm run db:coverage-fixtures
npm run db:verify
npm run db:test
npm run db:inspect
```

Root `npm ci` installs development dependencies for the standalone MCP check. Install the native source's own runtime dependency separately:

```sh
npm ci --prefix gas-mcp-server/native/gas-delivery
```

Install the native Python environment using [test setup](docs/testing.md#setup-and-troubleshooting), then run `npm run test:mcp` from the repository root. It starts MCPack over stdio and checks the original read capabilities; no model or AWS account is involved.

Expected verification: **5 customers, 25 orders, 25 order items**. The default customer is Ana Demo (`customer-a` / `CLI-DEMO-0001`), with seven orders. Her active order `ORD-DEMO-0025` is `out_for_delivery`, total **110000 minor units = UYU 1,100.00**. Its tracking number is `SEG-DEMO-0025`.

The fixed scenario clock is **2026-11-17 12:00 UTC**, displayed as **09:00 in Montevideo**. History is stable across runs; it does not become “today” every time you seed. Use the clock in `gas_demo.demo_metadata` when demonstrating relative-time questions.

Open `gas-mcp-server/` in Forge. Continue with [Workshop 5 — local Strands agent](docs/workshops/05-strands-agent.md). [Workshop 4](docs/workshops/04-agent-guidance.md) records resource/prompt authoring; the assertion follow-up is complete. [Workshop 1](docs/workshops/01-list-products.md), [Workshop 2](docs/workshops/02-check-serviceability.md) and [Workshop 3](docs/workshops/03-customer-history.md) record the five tool exercises.

## First agent connection

With the project open in Forge, from the repository root:

```sh
uv sync --project agent --locked
uv run --project agent --frozen python agent/main.py --check
npm run test:agent
```

The CLI defaults to Forge at `http://localhost:5173/mcp`. It reads `mcpack://gas-delivery/demo_policy`, retrieves `gas_delivery_assistant(question)` and checks the server-selected customer. See [Workshop 5](docs/workshops/05-strands-agent.md) for explicit provider/model selection, Spanish scenarios and execution limits. Use Python 3.12 and uv 0.13.9+; the agent environment is separate from the native Python worker.

The model selects the real MCP tools. The application displays their structured results as Spanish fact views: money, dates, saved prices, statuses and coverage notices do not depend on model prose. Replies without tool evidence use application-owned greetings/guidance; they cannot confirm or deny another person's registration. Explicit Spanish own-active-order questions also trigger a bounded fresh history read if the model omitted it. Unrecognized wording without evidence gets a controlled fallback, not a guessed answer. The client completes the returned history chain within its shared call/deadline limits; the MCP tool's original pagination contract remains unchanged.

[Workshop 6 — export and independent run](docs/workshops/06-standalone-export.md) advances the local part of the deployment roadmap without AWS. Its model-free acceptance command can also check Forge now:

```sh
uv run --project agent --frozen python agent/verify.py --mcp-url http://localhost:5173/mcp
```

## Spanish website and chat

After starting Forge or the exported MCPack server and PostgreSQL:

```sh
uv sync --project agent --locked
uv run --project agent --frozen python agent/web.py --mcp-url http://localhost:5174/mcp --provider bedrock --model amazon.nova-lite-v1:0 --region us-east-1 --trace
```

Open `http://localhost:8080` for the fictional provider page and embedded chat, or `/chat` for the full page. Change the MCP URL to port 5173 for Forge. Sending a question uses the selected provider; opening the page does not invoke a model. [Workshop 7](docs/workshops/07-spanish-web.md) covers Ollama, browser sessions, reset, same-origin embedding and verification. All listeners remain local, with fixed identity in local mode or a mapped machine identity in JWT mode.

[Workshop 8 — quote, confirm and create](docs/workshops/08-quote-order.md) records the completed hands-on Forge exercise and trusted CLI checkout. Continue with [Workshop 9 — agent checkout](docs/workshops/09-agent-checkout.md). Load the same local secret into the web backend and enable quotation/confirmation explicitly:

```sh
uv run --project agent --frozen --env-file .env python agent/web.py --checkout --mcp-url http://localhost:5173/mcp --provider bedrock --model amazon.nova-lite-v1:0 --region us-east-1 --trace
```

`npm run test:checkout` and `npm run test:web-checkout` use isolated schemas and no paid inference. They preserve your interactive history and stock. `npm run test:web-checkout:browser` adds a Chrome rehearsal. The automated read and write suites use isolated fixtures; do not reset manually created orders to run them.

## JWT identity and the next workshop

[Workshop 11](docs/workshops/11-jwt-identity.md) covers two synthetic machine clients, customer bindings, Forge authentication, the Strands/web agent, optional reuse of the working Cognito M2M pool, and an authenticated native export with Forge stopped.

```sh
npm run db:migrate
npm run test:identity
```

The second command runs an isolated signed-token/Node/Python/Strands/web integration suite with no cloud credentials or model inference. It needs the database and both Python environments. Authentication does not authorize an order automatically: the explicit confirmation button or trusted CLI confirmation is still required. No identity-provisioning or simulation tool is exposed to the model. A machine identity is not a substitute for individual browser login; see [ADR 002](docs/decisions/002-jwt-machine-identity.md).

[Workshop 12](docs/workshops/12-browser-login.md) adds **Iniciar sesión** to the Spanish page using a separate Cognito authorization-code/PKCE app client in the same pool. Start the web app with `--login-config` to require a distinct user session for the assistant, checkout and tracking. Access/refresh tokens remain in the backend; each user's access token reaches MCPack and its subject maps to an existing gas customer. The machine lab remains available separately. Configuration templates are in `config/`; `npm run test:login` and `npm run test:login:browser` exercise the new flow without AWS or inference. See [ADR 003](docs/decisions/003-browser-user-identity.md) for session and recovery boundaries.

## Daily commands

| Command | Effect |
| --- | --- |
| `npm run db:up` | Start PostgreSQL and wait for its health check |
| `npm run db:down` | Stop/remove the container; retain the named data volume |
| `npm run db:migrate` | Apply new migrations; reject edits to an applied migration |
| `npm run db:seed` | Insert the scenario once; subsequent runs preserve existing data |
| `npm run db:verify` | Check seeded facts and cross-table data consistency |
| `npm run db:test` | Negative constraint checks inside a rolled-back transaction |
| `npm run db:coverage-fixtures` | Add three synthetic addresses for the Python workshop; preserve existing data |
| `npm run db:inspect` | Show the configured demo customer and their order history |
| `npm run db:reset -- --confirm=gas-delivery-demo-local` | Delete/recreate only this lab's `gas_demo` schema and reseed |

Reset intentionally erases all work in the demo schema. Stop Forge/agent activity first. The command requires the synthetic scenario marker. It is not a backup mechanism; seed does not restore individually deleted rows. Later runtime scenarios will have their own persistence assertions.

PostgreSQL is published only at `127.0.0.1:54329`. If that port is occupied, update **both** `DB_PORT` and the port in `DATABASE_URL` in `.env`, then restart Compose. The hardcoded database password is a disposable local fixture, never an AWS credential. Local scripts reject non-local mode and remote database URLs.

## Project map

| Path | Purpose |
| --- | --- |
| `db/migrations/` | Versioned PostgreSQL schema |
| `db/fixtures/montevideo.json` | Spanish catalog, customers, addresses, zones and fixed clock |
| `scripts/lib/scenario.mjs` | Deterministic 25-order history and validation |
| `scripts/db.mjs` | Cross-platform Docker/psql orchestration |
| `tests/` and `db/verify.sql` | Fixture, configuration and real database checks |
| `docs/workshops/` | Manual Forge exercises, supplied code and agent walkthrough |
| `agent/` | Spanish Strands CLI/web backend, isolated Python environment and pinned dependency lock |
| `agent/static/` | Buildless Spanish landing page and embeddable chat |
| `gas-mcp-server/native/gas-delivery/` | Forge-generated native source; Node catalog/customer history and Python coverage |
| `gas-mcp-server/native/gas-delivery/services/` | Shared domain service helpers inside the exportable source |
| `gas-mcp-server/forge.project.json`, `gas-mcp-server/forge.cases.json` | Committed Forge project and named cases |

See [remaining release gates](docs/roadmap.md#remaining-release-gates), [roadmap and issues](docs/roadmap.md), [architecture](docs/architecture.md), [fixture reference](docs/data.md), [identity decision](docs/decisions/001-local-identity.md), [verification](docs/testing.md), and [working together](CONTRIBUTING.md).

No AWS resources are provisioned. `--check` and the automated tests make no model calls. Live Anthropic/Bedrock conversations incur provider inference charges even though the agent runs locally. Apache-2.0 license.

## Next: dispatch and delivery tracking

Follow [Workshop 10](docs/workshops/10-dispatch-tracking.md) to migrate without resetting data, author `get_order_tracking`, advance the Python simulator, and view a customer-scoped geographic route diagram. Use `npm run simulation -- step` for controlled rehearsal or `npm run simulation -- run` for automatic progress. The chat's `--tracking` option enables the map and tracking tool; `--checkout` remains the independent opt-in for ordering. Existing history is preserved. Trusted identity is now available in MCPack 0.10.0 and Forge 0.11.0 and integrated in Workshops 11–12. The next milestone is the temporary AWS deployment and final export rehearsal in the [roadmap](docs/roadmap.md).
