# Workshop 1: Create `list_products` in Forge

Goal: Diego declares a real native Node tool, wires a PostgreSQL query, executes it in Forge, and saves repeatable cases. The first exercise is now implemented under `gas-mcp-server/`. These instructions remain the walkthrough for reproducing it; reuse the existing project when continuing.

Prerequisite: complete README setup through `npm run db:verify`. Keep the database running. Use the existing local Forge 0.10.0 installation (Node 22+). PostgreSQL's lab port is 54329.

## 1. Create the project and declaration

In Forge **Projects**, open the `gas-mcp-server/` directory inside this repository. It contains the committed `forge.project.json`. For a fresh recreation, create the project at that same path. The repository root owns database commands; `gas-mcp-server/` is the Forge project root.

Choose **Add tool** and create a **Native MCPack** source with ID `gas-delivery`, Node runtime, tool name `list_products`. Spanish description:

> Lista los productos disponibles del catálogo de demostración, con precios en centésimos de UYU y existencias actuales. Puede filtrar por categoría. No crea pedidos.

The new source should be under `gas-mcp-server/native/gas-delivery/` (relative to the repository). Confirm the path Forge actually created. On **Definition → Edit as JSON**, use this **input schema** (not the whole manifest):

```json
{
  "type": "object",
  "properties": {
    "category": {
      "type": "string",
      "description": "Categoría opcional del producto.",
      "enum": ["cylinder_exchange", "filled_cylinder", "portable_stove"]
    }
  },
  "additionalProperties": false
}
```

Save the definition. Note the generated worker module path and handler key. Use the key Forge bound; if it differs from `list_products`, change the example key below to match rather than changing unrelated bindings.

## 2. Install the source-owned dependency

In a terminal at the repository root:

```sh
cd gas-mcp-server/native/gas-delivery
npm ci
```

For a fresh source without a package file, use `npm init -y`, `npm pkg set private=true --json`, `npm pkg set license=Apache-2.0`, and `npm install --save-exact pg@8.23.1`; remove the generated `main` and placeholder `test` script. For this checkout, `npm ci` is sufficient. `.mjs` modules work independently of the package's type setting. Commit this source's `package.json` and `package-lock.json`; ignore `node_modules`. Keep future helpers inside this source so they can be exported.

## 3. Pass the environment into Forge and its worker

The root `.env` is read by this repository's npm database commands. It is **not** automatically read by a Forge process launched elsewhere or by MCPack.

In the terminal that starts Forge, set the following variables, then use your usual Forge start command. Git Bash/MINGW64, macOS or Linux:

```sh
export APP_ENV=local
export DEMO_CUSTOMER_ID=customer-a
export DATABASE_URL='postgresql://demo:demo_local_only@127.0.0.1:54329/gas_delivery_demo'
```

PowerShell:

```powershell
$env:APP_ENV = 'local'
$env:DEMO_CUSTOMER_ID = 'customer-a'
$env:DATABASE_URL = 'postgresql://demo:demo_local_only@127.0.0.1:54329/gas_delivery_demo'
```

Restart an already-running Forge process after changing its parent environment. If you changed the database port, adjust the URL too. This workshop assumes Forge runs directly on your machine, not inside Docker; container loopback refers to the container itself.

In the selected worker's configuration in `mcpack.json`, add/merge this field, preserving the generated runtime/module and other settings:

```json
"inheritEnv": ["APP_ENV", "DATABASE_URL", "DEMO_CUSTOMER_ID"]
```

This tool reads public catalog data and does not yet use the customer selector. It is forwarded to establish the later owned-history workflow. The database script's local guard is not a reusable authentication implementation.

## 4. Wire the first handler

For this first, otherwise-empty generated Node worker, replace the placeholder with the following code in Forge's **Code** editor. If the module already contains other capabilities, merge the import/pool/handler/cleanup into the existing factory instead of replacing them.

```js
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
```

Save and reload. The pool persists with the worker and closes when Forge reloads it. The abort checks do not themselves cancel an executing SQL query; the database statement timeout bounds this simple read. Unexpected exceptions are handled by the runtime; do not return raw database errors/connection URLs to the agent.

## 5. Run and save cases

| Case | Input | Expected |
| --- | --- | --- |
| All products | `{}` | `/structuredContent/count` = `5`, currency `UYU` |
| Exchanges | `{"category":"cylinder_exchange"}` | count `3`; first SKU `EX-ACERO-13`; its priceMinor `95000` |
| New filled cylinder | `{"category":"filled_cylinder"}` | count `1`; SKU `NV-ACERO-13` |
| Portable stove | `{"category":"portable_stove"}` | count `1`; SKU `COCINA-PORTATIL` |
| Invalid category | `{"category":"industrial"}` | Input rejected before dispatch; validation path `/category` |
| Unexpected customer argument | `{"customer_id":"customer-b"}` | Input rejected before dispatch; validation path `/customer_id` |

Use **Save as case** and choose exact JSON Pointer assertions. For the two invalid cases, choose **Expected outcome → Input rejected before dispatch** and enter the input path from the table in **Expected validation path**. Use JSON mode to enter an unknown enum or extra property; you do not need a successful tool execution first. See the [step-by-step validation guide](../testing.md#saving-validation-failures-in-forge). Avoid timestamp assertions. Current inventory changes in later order exercises, so don't freeze stock expectations unnecessarily. The tool reads the database and must not contain hardcoded copies of the catalog.

For an independent read-only check, from the repository root:

```sh
docker compose exec -T db psql -X -U demo -d gas_delivery_demo -c "SELECT sku, price_minor, currency FROM gas_demo.products ORDER BY sku;"
```

## 6. Commit the real authoring output

Review `git status` and commit `gas-mcp-server/forge.project.json`, `gas-mcp-server/forge.cases.json`, native manifest/worker modules and the source-owned package/lockfile. Check that no password was written into literal manifest environment values; use `inheritEnv`. Do not commit `.env` or `node_modules`.

The exercise is complete when Forge executes the database-backed tool and its saved cases pass. Report any path, dependency, schema or reload friction before moving on. Next we add the Python coverage worker to **the same native source**, followed by owned history.

Reference: [Forge developer guide](https://github.com/ModernSoftware/modern-mcp-forge/blob/v0.10.0/docs/developer-guide.md) and [native authoring](https://github.com/ModernSoftware/modern-mcp-forge/blob/v0.10.0/docs/native-authoring.md).

Continue with [Workshop 2 — Python delivery coverage](02-check-serviceability.md).
