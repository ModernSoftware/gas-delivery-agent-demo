# Gas Delivery Agent Demo

A Spanish-language, local-first lab demonstrating **Modern MCP Forge → MCPack → Strands Agents → Terraform/AWS**. Working fictional provider: **Gas a Casa — Demo**.

**Current stage: local foundation.** The database, deterministic fixtures, setup commands and verification checks are implemented. The MCP tools, agent, website, JWT propagation, Cognito and AWS deployment are upcoming work. All customers, addresses, products, prices, orders and payments are fictional. No gas is sold or delivered.

Diego creates the Forge project, declares each tool and wires/tests its handler. Supporting code and infrastructure arrive incrementally through pull requests. This repository intentionally does **not** include a pre-created `forge.project.json`, `mcpack.json`, native worker or `forge.cases.json` yet.

## Start here

Prerequisites: Git, **Node 22.16+**, Docker Desktop using Linux containers (Windows/macOS) or Docker Engine + the Compose plugin (Linux). Start Docker before running the commands. PostgreSQL need not be installed on the host. Forge is installed separately; use the existing Forge 0.10.0 workbench for the first workshop.

After the foundation PR is merged:

```sh
git clone https://github.com/ModernSoftware/gas-delivery-agent-demo.git
cd gas-delivery-agent-demo
```

To review the foundation before merge, check out `feat/local-foundation` after cloning. In Git Bash, macOS or Linux:

```sh
cp .env.example .env
```

In PowerShell, use `Copy-Item .env.example .env`. Then, in either shell:

```sh
npm ci
npm run check
npm test
npm run db:up
npm run db:migrate
npm run db:seed
npm run db:verify
npm run db:test
npm run db:inspect
```

`npm ci` currently installs no application dependencies; the foundation uses Node's standard library. Native tool dependencies will belong to the source created in Forge.

Expected verification: **5 customers, 25 orders, 25 order items**. The default customer is Ana Demo (`customer-a` / `CLI-DEMO-0001`), with seven orders. Her active order `ORD-DEMO-0025` is `out_for_delivery`, total **110000 minor units = UYU 1,100.00**. Its tracking number is `SEG-DEMO-0025`.

The fixed scenario clock is **2026-11-17 12:00 UTC**, displayed as **09:00 in Montevideo**. History is stable across runs; it does not become “today” every time you seed. Use the clock in `gas_demo.demo_metadata` when demonstrating relative-time questions.

Next: follow [Workshop 1 — create the Node catalog tool in Forge](docs/workshops/01-list-products.md).

## Daily commands

| Command | Effect |
| --- | --- |
| `npm run db:up` | Start PostgreSQL and wait for its health check |
| `npm run db:down` | Stop/remove the container; retain the named data volume |
| `npm run db:migrate` | Apply new migrations; reject edits to an applied migration |
| `npm run db:seed` | Insert the scenario once; subsequent runs preserve existing data |
| `npm run db:verify` | Check seeded facts and cross-table data consistency |
| `npm run db:test` | Negative constraint checks inside a rolled-back transaction |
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
| `docs/workshops/` | Manual Forge exercises and supplied code to wire |
| `native/gas-delivery/` | **Created by you in Forge later**; one exportable mixed-language source |
| `forge.project.json`, `forge.cases.json` | **Generated/saved through Forge later**, then committed |

See [roadmap and issues](docs/roadmap.md), [architecture](docs/architecture.md), [fixture reference](docs/data.md), [identity decision](docs/decisions/001-local-identity.md), [verification](docs/testing.md), and [working together](CONTRIBUTING.md).

No AWS resources are needed for this stage. A later local agent may use paid Bedrock inference; the current setup makes no model calls. Apache-2.0 license.
