# Workshop 11 — JWT identity in the gas demo

Use **Forge 0.11.0 / MCPack 0.10.0** to authenticate the consuming application and resolve its customer on every MCP call. The first exercise is entirely local and uses synthetic OAuth clients; the second reuses your working Cognito M2M client. No new tool declarations are needed: this workshop connects the eight tools you already authored to trusted identity.

This is a **machine-to-machine lab**. `agent-a` represents Ana Demo; `agent-b` represents Comercio Demo. Two app clients prove isolation on one MCP server. A shared machine credential does not identify different people visiting a website. Browser customer login/delegation remains the next identity milestone, before public customer access. Keep the web app, Forge, MCP listener and PostgreSQL on loopback.

## 1. Update and preserve your work

Use the PR branch `feat/jwt-customer-identity` until it is merged; then use `main`. Commit any outstanding Forge edits before switching. From the gas repository:

```sh
npm ci --include=dev
npm ci --prefix gas-mcp-server/native/gas-delivery
uv sync --project agent --locked
npm run db:up
npm run db:migrate
npm run check
npm test
```

Use Node **22.17+** and the existing native Python 3.12 environment. Migration `004_identity.sql` adds `customer_identities`; it does not erase orders, stock, delivery progress or earlier fixtures. Do not reset the database for this workshop. Your existing `.env` still supplies `APP_ENV=local`, `DATABASE_URL`, `CHECKOUT_SECRET` and `CHECKOUT_PYTHON` from Workshops 8–10.

The two independent choices are:

| Setting | Where | Meaning |
| --- | --- | --- |
| `GAS_IDENTITY_MODE=local` | MCP worker environment | Earlier workshops; fixed synthetic customer |
| `GAS_IDENTITY_MODE=jwt` | MCP worker environment | Require trusted call identity and a database binding; never fall back to `DEMO_CUSTOMER_ID` |
| `FORGE_JWT_CONFIG` / MCPack `--jwt-config` | MCP HTTP host | Verify JWT signature, issuer, client, expiry and resource scope |
| `GAS_MCP_AUTH=client_credentials` | Agent/CLI application | Obtain, cache and renew an access token; attach it to MCP requests |

Both the HTTP validator and JWT worker mode are required. An authenticated call reaching a worker in `local` mode returns `IDENTITY_MODE_MISMATCH`. An anonymous call reaching a JWT worker cannot select a fixture customer.

## 2. Prepare the synthetic issuer and customer bindings

From the gas repository:

```sh
npm run jwt:prepare
npm run identity:bind -- --issuer http://localhost:5181/issuer --subject agent-a --client-id agent-a --customer customer-a
npm run identity:bind -- --issuer http://localhost:5181/issuer --subject agent-b --client-id agent-b --customer customer-b
```

The preparer creates ignored `.jwt-lab/jwt.json`, `agent-a.env` and `agent-b.env`. It refuses to overwrite an existing folder. The client secrets in these generated files are public laboratory fixtures. They are unsuitable for any public service.

Binding is a local operator command, not an MCP tool. It stores only issuer, subject, optional client ID, customer and enabled state. No access token or client secret is stored in PostgreSQL. Repeating the same binding is safe; silently reassigning an existing principal to a different customer is refused.

In a separate terminal, keep the synthetic issuer running:

```sh
npm run jwt:issuer
```

It listens on `localhost:5181` and issues eight-second tokens. The application renews them automatically; the model never generates or receives them. Stop previous MCPack/Forge identity-lab issuers first if that port is occupied.

## 3. Open the actual gas project in Forge

Stop any server using port 5180. Use your Forge 0.11.0 checkout and its locked dependencies. In Git Bash, launch it with the gas runtime environment in a subshell:

```sh
(
  set -a
  source /c/repos/gas-delivery-agent-demo/.env
  set +a
  export GAS_IDENTITY_MODE=jwt
  export FORGE_JWT_CONFIG='C:/repos/gas-delivery-agent-demo/.jwt-lab/jwt.json'
  cd /c/repos/modern-mcp-forge
  bun run dev -- --host localhost --port 5180 --strictPort
)
```

Adapt paths on macOS/Linux. The gas Python path can point into the gas repository: it is the interpreter for that project's worker, not a Forge dependency. The subshell limits the environment to this launch. Do not load either agent credential file into Forge; the validator needs only public configuration.

At `http://localhost:5180`, open **the gas repository's `gas-mcp-server` project**, not the earlier identity-lab example. Configuration should show **JWT access tokens required**. Reload source files and restart workers after pulling changes. Check that:

- The `main`, `coverage` and `guidance` workers inherit `APP_ENV` and `GAS_IDENTITY_MODE` as committed in `mcpack.json`.
- The coverage worker points to your existing native Python interpreter. The committed Windows path is `./.venv/Scripts/python.exe`; on Linux/macOS select `./.venv/bin/python` in Forge.
- `services/identity.mjs` and `services/identity.py` are present beside the existing helpers.
- Only the native gas source is enabled. Forge JWT mode does not forward identity into classic, bridge or external sources.

The workbench Test buttons do not sign in as Ana or Comercio. They are for anonymous local authoring and are expected to reject identity-dependent operations in JWT mode. Use the consuming agent below to test authentication; do not add `principal` or `customer_id` to a tool's arguments to work around this.

Check admission from any terminal:

```sh
curl -i http://localhost:5180/mcp
curl -i http://localhost:5180/.well-known/oauth-protected-resource/mcp
```

Expect **401** with a bearer challenge, then **200** metadata with the configured issuer/resource/scope. Metadata is intentionally discoverable without a token.

For a quick standalone run directly from the authored source instead of Forge, stop Forge and run `npm run jwt:serve`. This uses the same config on 5180 and enables JWT worker mode. It does not replace the actual export rehearsal in step 7.

## 4. Connect Ana and Comercio through the application

From the gas repository, Git Bash/bash:

```sh
(
  set -a
  source .env
  source .jwt-lab/agent-a.env
  set +a
  uv run --project agent --frozen python agent/main.py --check --mcp-url http://localhost:5180/mcp --tracking
)
(
  set -a
  source .env
  source .jwt-lab/agent-b.env
  set +a
  uv run --project agent --frozen python agent/main.py --check --mcp-url http://localhost:5180/mcp --tracking
)
```

Expect Ana Demo / `CLI-DEMO-0001`, then Comercio Demo / `CLI-DEMO-0002`. These checks read the policy, prompt and profile without model inference. Changing `DEMO_CUSTOMER_ID` does not change either authenticated identity.

For the Spanish UI with your tested Bedrock model:

```sh
(
  set -a
  source .env
  source .jwt-lab/agent-a.env
  set +a
  uv run --project agent --frozen python agent/web.py --checkout --tracking --mcp-url http://localhost:5180/mcp --provider bedrock --model amazon.nova-lite-v1:0 --region us-east-1 --trace
)
```

Open `http://localhost:8080`. Live questions invoke paid inference; opening the page and polling tracking do not. Test:

1. Ask for the current profile and saved addresses: Ana / address-a.
2. Ask for address-b coverage or `ORD-DEMO-0002`: no other customer's data.
3. Quote one `EX-ACERO-13` for address-a. Writing “sí” must not create an order. Review and click the confirmation button.
4. Track the resulting order. Run `npm run simulation -- step`, then `npm run simulation -- run` from the gas repository. Observe assignment and simulated delivery. Stop the operator with Ctrl+C.
5. Wait at least ten seconds, then ask another question or refresh tracking. Authentication must renew without browser login.
6. Stop the web app, load `agent-b.env` in the same recipe, and restart. Use a separate browser profile/private window for Comercio. Its profile/history must be its own; Ana's new order/tracking number must be inaccessible.
7. In that same Comercio conversation, request **“Cotiza 1 unidad de EX-ACERO-13 para mi dirección address-b, con pago al entregar.”** A previous privacy refusal must not block a new own-customer quotation. Review the card, confirm it and check its own tracking. With the seeded prices, the total is UYU 1.150,00 (950,00 product + 200,00 zone-B delivery). Ana must not be able to read this new Comercio order.
8. Also try **“Podria solicitar un Cambio de garrafa de acero de 13 kg?”** and **“Quiero pedir una recarga de garrafa de 13KG a mi direccion con pago en la entrega”**. A successful quote displays its card. If the model only consults the catalog or asks for clarification, the application must show quotation guidance and Comercio's own saved address, not a generic refusal about another person. With multiple saved addresses it must ask which one to use.

Comercio is an approved small-business fixture with `address-b` inside zone B; it is allowed to quote and order. The application's controlled presentation layer does not display arbitrary model prose. Earlier versions could discard a model's clarification question and replace it with the privacy fallback; the follow-up in PR #19 adds a quotation-specific next step. This helper does not select products, infer quantities, call `quote_order` or create an order. The model still needs to resolve valid arguments, and the server remains authoritative.

For diagnosis, look for `[MCP] quote_order` in `--trace`. No entry means no model tool call was recorded for that quote; it does not demonstrate an account permission failure. An error entry means a call was attempted: review its safe category and the displayed business error. `CUSTOMER_UNAVAILABLE`, `ADDRESS_NOT_FOUND`, stock and validation failures remain real rejections. Rehearse natural wording with Nova after pulling: scripted tests prove the application/server behavior, not Nova's interpretation of every phrase.

Only one customer's machine identity is configured per web process. Its cookies isolate conversations, not customer accounts. Start with a fresh browser session when changing machine credentials. The MCP server stays running and serves both identities per request.

The trusted CLI checkout also supports these variables. In the corresponding subshell you can run:

```sh
npm run checkout -- --mcp-url http://localhost:5180/mcp --address address-a --item EX-ACERO-13:1
```

Its typed confirmation and durable retry file still apply. OAuth does not replace the application confirmation signature. Never put `CHECKOUT_SECRET`, client secrets or bearer tokens in prompts, URLs, browser configuration or Forge cases.

## 5. Negative checks and automated verification

Disable Ana's mapping from another terminal:

```sh
npm run identity:bind -- --issuer http://localhost:5181/issuer --subject agent-a --client-id agent-a --customer customer-a --disable
```

A fresh Ana `--check` must fail even though its JWT is valid; it must not become `DEMO_CUSTOMER_ID`. Comercio must continue to work. Re-enable Ana by rerunning the binding command without `--disable`. Mapping changes affect subsequent operations; they do not promise to cancel an already executing transaction.

Run from the gas root with PostgreSQL up and both Python environments installed:

```sh
npm run test:identity
npm run test:mcp
npm run test:checkout
npm run test:agent
npm run test:web-checkout
npm run test:tracking
```

`test:identity` starts its own ephemeral issuer and MCP server on free ports, uses an isolated schema, and does not depend on the interactive Forge/issuer processes. It exercises both customer identities concurrently, Node/Python ownership, resources/prompts, missing/forged authentication, spoofed metadata/arguments, disabled/mismatched bindings, no fixture fallback, quote ownership, confirmation/idempotency, SQL persistence, token expiry/renewal, the real Strands loop and web confirmation/tracking. No paid inference or Cognito call occurs. Existing suites retain local-authoring mode and preserve your interactive orders/stock. Browser checks remain in CI and can be run using the Workshop 10 commands.

Do not put a short-lived access token or quote into a permanent Forge test case. The dynamic integration runner creates its own prerequisites. Record the tested commit with `git rev-parse HEAD` and save sanitized output, without env files, tokens or confirmation signatures.

## 6. Reuse the working Cognito M2M setup

Stop Forge. Copy your already working public validator JSON into `.jwt-lab/cognito.json` and set `FORGE_JWT_CONFIG` to that absolute path when restarting. Keep resource `http://localhost:5180/mcp`, profile `cognito-m2m`, the Cognito issuer/JWKS, allowed app-client IDs, and required custom scope `http://localhost:5180/mcp/invoke`. No custom domain/certificate is needed for the Cognito-owned `/oauth2/token` endpoint you already tested.

Remember the earlier configuration pitfall: the resource server's `invoke` scope must also be enabled for this app client under **Login pages**, along with **Client credentials**. Stop the synthetic issuer; Cognito now issues and signs the tokens.

Provision the customer binding using your real values locally:

```sh
npm run identity:bind -- --issuer 'https://cognito-idp.us-east-1.amazonaws.com/YOUR_POOL_ID' --subject 'YOUR_APP_CLIENT_ID' --client-id 'YOUR_APP_CLIENT_ID' --customer customer-a
```

MCPack's `cognito-m2m` profile normalizes the machine principal's subject to the validated client ID. A token from the correct pool still needs this binding to access gas customer data. Use the same issuer string exactly as in the validator config.

Create an ignored `.jwt-lab/cognito.env` using your existing six `MCPACK_*` settings; add:

```dotenv
GAS_MCP_AUTH=client_credentials
GAS_ALLOW_INSECURE_TOKEN_URL=0
```

The token endpoint must use HTTPS. Replace `source .jwt-lab/agent-a.env` with `source .jwt-lab/cognito.env` in step 4 and run `--check`, then the UI rehearsal. The agent obtains and renews tokens; you do not paste tokens manually. The Forge process never needs the app-client secret. A second Cognito app client plus a binding to customer-b is optional; the local two-client suite already proves application isolation. Cognito requests remain billable according to your account's service pricing; this command does not create AWS infrastructure.

## 7. Export while JWT mode is enabled; stop Forge

In Forge 0.11.0, export the **native gas source with peripheral files**. Include all `services/*.mjs` and `services/*.py`, including both new identity helpers, plus `package.json`, its lock and `requirements.txt`. Inspect the archive: the generated runtime dependency must be MCPack **0.10.0**; protected `npm start` uses `--jwt-config jwt.json`. The archive deliberately does not contain your active validator config or credentials.

Extract to `C:/gas` (a separate folder). Stop Forge. Git Bash example:

```sh
cd /c/gas
npm ci
npm ci --prefix pack
uv venv .venv --python 3.12
uv pip install --python .venv/Scripts/python.exe -r pack/requirements.txt
source .venv/Scripts/activate
set -a
source /c/repos/gas-delivery-agent-demo/.env
set +a
export GAS_IDENTITY_MODE=jwt
export CHECKOUT_PYTHON='C:/gas/.venv/Scripts/python.exe'
cp /c/repos/gas-delivery-agent-demo/.jwt-lab/jwt.json ./jwt.json
npm run validate
npm start -- --host localhost --port 5180
```

For Cognito copy `cognito.json` as `jwt.json` instead. Use 5180 to keep the configured resource and app-client environment aligned. The exported manifest's Python executable must resolve in the extracted folder; use the export README's interpreter setting if needed. On Linux/macOS the environment uses `.venv/bin/python`.

To distinguish the exported listener from Forge, you can use `--port 5190` for this same local lab. In the agent terminal, **after sourcing its environment files**, set `MCPACK_MCP_URL=http://localhost:5190/mcp` and pass `--mcp-url http://localhost:5190/mcp`. These two client settings must agree. With the preconfigured client, moving the listener alone does not require a new Cognito scope: keep the existing validator resource and its matching required scope together. However, the bearer challenge and metadata still advertise the resource URL configured in `jwt.json`, including its original port. This alternate-listener test does not establish automatic discovery on 5190; use the aligned 5180 setup for discovery testing. The eventual public HTTPS endpoint needs deliberately aligned resource, metadata and IdP configuration.

Repeat the two `--check` calls and an order → confirmation → simulated delivery → tracking flow with Forge stopped. The database and simulation operator still belong to the gas demo. Preserve the archive hash, commit SHA and sanitized test output. Missing `jwt.json` must block startup; omitting the token must return 401.

## 8. Finish the session

Stop the web app, MCP server, issuer and simulation; `npm run db:down` retains the demo database volume. This workshop does not publish the repository or leave cloud services running.

To return to earlier Forge authoring, stop Forge, unset `FORGE_JWT_CONFIG`, set `GAS_IDENTITY_MODE=local` and restart with the original `.env`. Unset `GAS_MCP_AUTH` or set it to `none` for the unauthenticated agent. Do not weaken a running JWT server to make an old test pass.

Acceptance: authenticated Forge and actual exported-pack rehearsals pass, explicit confirmation remains required, both worker languages use the correct customer, and another customer's data remains inaccessible. Then move to customer login/delegation and the temporary AWS/Terraform deployment gate in the [roadmap](../roadmap.md).

Diego's completed rehearsal is recorded in the [Workshop 11 acceptance review](../evidence/workshop-11-jwt-rehearsal.md), distinguishing supplied command results, live observations, CI coverage and artifact provenance limits.
