# Gas Delivery Agent Demo

A Spanish-language, local-first lab demonstrating **Modern MCP Forge → MCPack → Strands Agents → Terraform/AWS**. Working fictional provider: **Gas a Casa — Demo**.

**Current stage: local Spanish Strands chat with optional agent quoting and explicit web confirmation.** Seven Node/Python tools, a policy resource and a Spanish prompt are authored, with 39 Forge tool cases. Workshop 8's CLI quote/confirmation/retry rehearsal is accepted; [Workshop 9](docs/workshops/09-agent-checkout.md) adds a review card and durable recovery. The model can propose a quote, but only a separate application confirmation can create an order. Default CLI/web remain read-only. Dispatch, trusted JWT propagation, Cognito and AWS deployment are upcoming. All customers, addresses, products, prices, orders and payments are fictional. No gas is sold or delivered.

Diego creates the Forge project, declares each tool and wires/tests its handler. Supporting code and infrastructure arrive incrementally through pull requests. His Forge-generated project, native manifest, Node/Python workers and named cases are committed under `gas-mcp-server/`.

## Start here

Prerequisites: Git, **Node 22.16+**, Docker Desktop using Linux containers (Windows/macOS) or Docker Engine + the Compose plugin (Linux). Start Docker before running the commands. PostgreSQL need not be installed on the host. Forge is installed separately; use the existing Forge 0.10.0 workbench for the first workshop.

Clone the merged foundation:

```sh
git clone https://github.com/ModernSoftware/gas-delivery-agent-demo.git
cd gas-delivery-agent-demo
```

To review Workshop 9 before merge, check out `feat/agent-checkout` after cloning. It builds on the authored Workshop 8 bindings in PR #15. In Git Bash, macOS or Linux:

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

Install the native Python environment using [test setup](docs/testing.md#setup-and-troubleshooting), then run `npm run test:mcp` from the repository root. It starts MCPack over stdio and calls all five real tools; no model or AWS account is involved.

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

Open `http://localhost:8080` for the fictional provider page and embedded chat, or `/chat` for the full page. Change the MCP URL to port 5173 for Forge. Sending a question uses the selected provider; opening the page does not invoke a model. [Workshop 7](docs/workshops/07-spanish-web.md) covers Ollama, browser sessions, reset, same-origin embedding and verification. All listeners remain local, and customer identity still comes from MCP server configuration.

[Workshop 8 — quote, confirm and create](docs/workshops/08-quote-order.md) records the completed hands-on Forge exercise and trusted CLI checkout. Continue with [Workshop 9 — agent checkout](docs/workshops/09-agent-checkout.md). Load the same local secret into the web backend and enable quotation/confirmation explicitly:

```sh
uv run --project agent --frozen --env-file .env python agent/web.py --checkout --mcp-url http://localhost:5173/mcp --provider bedrock --model amazon.nova-lite-v1:0 --region us-east-1 --trace
```

`npm run test:checkout` and `npm run test:web-checkout` use isolated schemas and no paid inference. They preserve your interactive history and stock. `npm run test:web-checkout:browser` adds a Chrome rehearsal. The earlier read-only baseline tests still expect original fixture counts; do not reset manually created orders merely to run the new isolated checkout suites.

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

See [roadmap and issues](docs/roadmap.md), [architecture](docs/architecture.md), [fixture reference](docs/data.md), [identity decision](docs/decisions/001-local-identity.md), [verification](docs/testing.md), and [working together](CONTRIBUTING.md).

No AWS resources are provisioned. `--check` and the automated tests make no model calls. Live Anthropic/Bedrock conversations incur provider inference charges even though the agent runs locally. Apache-2.0 license.
