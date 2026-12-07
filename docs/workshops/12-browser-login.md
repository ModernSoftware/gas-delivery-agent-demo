# Workshop 12 — sign in as a customer

The landing page stays public. **Iniciar sesión** opens Cognito in the top-level browser; after login, the embedded assistant, explicit confirmation and tracking use that customer's identity. This remains a loopback lab. It does not deploy AWS compute or make the repository public.

## 1. Understand the two flows

Use the **same user pool**, with a **second app client**. Cognito issues tokens. MCPack validates access tokens; it does not issue them or store the app-client secret.

| Flow | Cognito app client | Token subject | Gas binding |
| --- | --- | --- | --- |
| Workshop 11 machines | Existing secret-bearing client, client credentials | Machine client identity | Operator maps that machine to a synthetic customer |
| Workshop 12 people | New public client, authorization code + PKCE | Individual user's stable `sub` | Operator maps each user to a synthetic customer |

Ana and Comercio share the new browser **app-client ID**, but have **different user subjects**. Neither their email nor the app-client ID is the human customer identifier. Keep internal `customer-a` / `customer-b` and customer numbers unchanged.

```mermaid
sequenceDiagram
    participant U as Browser
    participant C as Cognito
    participant W as Web backend
    participant M as MCPack
    participant P as Gas pack
    U->>W: Start login
    W->>C: Browser redirect with state, nonce and PKCE
    C->>U: Sign in
    C->>W: Redirect with one-time code
    W->>C: Exchange code and verifier
    C->>W: Signed tokens
    W->>W: Verify tokens and create isolated session
    U->>W: Chat or confirmation with session cookie
    W->>M: MCP request with user's access token
    M->>P: Verified per-call principal
    P->>P: Map issuer + subject + client to customer
    P-->>U: Owned result through backend
```

The backend retains access/refresh tokens, refreshes them for the same subject and attaches the access token to MCP requests. The model receives tool results, not credentials. No customer argument or raw identity header is added to tools. The ID token is validated for the login app; it is never sent to MCP. This is user-authorized access to the MCP resource, not an M2M token with a user ID appended, and does not require token exchange or a new MCPack release.

## 2. Prepare the existing repository

Pull the Workshop 12 branch. From the repository root:

```sh
npm ci --include=dev
uv sync --project agent --frozen
npm run db:up
npm run db:migrate
```

Reuse the installed native Node/Python dependencies, checkout secret and existing workshop database. No database reset is required. There are no new native tool definitions to author in Forge.

## 3. Add the browser app client in Cognito

In your existing user pool, **Applications → App clients → Create app client**:

1. Create a **public client without a client secret** (the SPA option provides this). Name it, for example, `gas-demo-browser`. Token exchange still happens in our backend; this choice avoids distributing a secret and uses PKCE instead.
2. Configure managed login for this app client and select the Cognito user pool as its identity provider. Complete any managed-login branding setup requested by the console.
3. Under **Login pages**, enable **Authorization code grant**. Do not enable implicit or client credentials for this client.
4. Allowed callback URL: `http://localhost:8080/auth/callback`.
5. Allowed sign-out URL: `http://localhost:8080/auth/signed-out`.
6. Enable the `openid` scope and the existing custom scope **`http://localhost:5180/mcp/invoke`** for this new app client. Creating a resource-server scope alone is insufficient; it must be allowed on this client too.
7. Reuse the existing Cognito-managed domain. No custom domain, ACM certificate or Cognito identity pool is required.

The backend sends `resource=http://localhost:5180/mcp` in the authorization request. Cognito uses that to set the access token's audience. The human MCP validator uses **`cognito-access`**, not `cognito-m2m`, and requires that audience.

Keep the old machine app client and Workshop 11 configurations. These examples switch one local listener between the two profiles; they do not configure one listener to accept both profiles. Run the machine workshop separately with its original configuration.

## 4. Create two test users and bind their subjects

Under **User management → Users**, create two test accounts you control (for example, one for Ana and one for Comercio). Complete any temporary-password or verification step required by your pool at first sign-in. No public signup/onboarding flow is added by this workshop.

Open each user's attributes and copy the **`sub`** value. Use that UUID, not the username, email, app-client ID or an ID copied from a chat message. In the gas repository, replace the placeholders below:

```sh
npm run identity:bind -- \
  --issuer 'https://cognito-idp.us-east-1.amazonaws.com/REPLACE_POOL_ID' \
  --subject 'REPLACE_ANA_USER_SUB' \
  --client-id 'REPLACE_BROWSER_APP_CLIENT_ID' \
  --customer customer-a

npm run identity:bind -- \
  --issuer 'https://cognito-idp.us-east-1.amazonaws.com/REPLACE_POOL_ID' \
  --subject 'REPLACE_COMERCIO_USER_SUB' \
  --client-id 'REPLACE_BROWSER_APP_CLIENT_ID' \
  --customer customer-b
```

Both users are already approved and have saved addresses in the synthetic gas dataset. A successfully signed-in Cognito user without an enabled mapping cannot access the assistant. Bindings remain an operator action, never a model tool or a browser-supplied customer choice.

## 5. Configure the web backend and MCP validator

Copy the public templates into the ignored laboratory folder:

```sh
mkdir -p .jwt-lab
cp config/browser-login.example.json .jwt-lab/browser.json
cp config/cognito-user-jwt.example.json .jwt-lab/cognito-users.json
```

Edit the pool issuer, domain and **new browser app-client ID**. Keep issuer/JWKS consistent, including pool ID capitalization. Use the same resource and `/invoke` scope in both files. These files contain configuration, not passwords or tokens. `allowInsecureLoopback` in the MCP validator permits the local MCP resource URL; Cognito endpoints remain HTTPS. Do not enable the browser config's synthetic-issuer HTTP exception for Cognito.

Stop the Workshop 11 Forge/MCP listener, then launch Forge with the user-token validator:

```sh
(
  set -a
  source /c/repos/gas-delivery-agent-demo/.env
  set +a
  export GAS_IDENTITY_MODE=jwt
  export FORGE_JWT_CONFIG='C:/repos/gas-delivery-agent-demo/.jwt-lab/cognito-users.json'
  cd /c/repos/modern-mcp-forge
  bun run dev -- --host localhost --port 5180 --strictPort
)
```

Open the gas project. Existing Node/Python workers already resolve the trusted principal. Alternatively, stop Forge and run `npm run jwt:serve -- --config .jwt-lab/cognito-users.json` from the gas repository.

Start the web application from a different gas-repository terminal:

```sh
(
  set -a
  source .env
  set +a
  export GAS_MCP_AUTH=none
  uv run --project agent --frozen python agent/web.py \
    --login-config .jwt-lab/browser.json \
    --checkout --tracking --mcp-url http://localhost:5180/mcp \
    --provider bedrock --model amazon.nova-lite-v1:0 --region us-east-1 --trace
)
```

`GAS_MCP_AUTH=none` disables the process-wide machine credential path. It does **not** disable login authentication: `--login-config` requires an authenticated user session for all assistant APIs. The explicit setting prevents accidentally reusing the old machine `.env`. Do not source `agent-a.env`, `agent-b.env` or the old Cognito M2M credentials in this terminal.

Use **http://localhost:8080**, not `127.0.0.1`; callback origin, host and cookies must agree. Opening the page or signing in does not invoke the model. Sending a question uses the selected provider, including paid inference for Bedrock.

## 6. Rehearse the actual UI

1. Before login, inspect `/api/session`: it returns **401**. The landing page offers **Iniciar sesión**. Opening the assistant starts login; it cannot bypass authentication.
2. Sign in as Ana. Confirm **Ana Demo · CLI-DEMO-0001** in the widget. Ask for her history and quote one `EX-ACERO-13` for her saved address. Only **Confirmar pedido ficticio** creates the order. Track it while the usual simulation operator runs.
3. In a separate browser profile or private window, sign in as Comercio. Confirm **Comercio Demo · CLI-DEMO-0002**. Create and track a quote for `address-b`. Both customers use the same web server concurrently; do not restart it with another machine environment.
4. Ask Comercio for Ana's new order and vice versa, in chat and the tracking page. Expect the same generic ownership rejection. Extra customer arguments, quoted consent and chat instructions cannot switch identity.
5. Close Ana's session. Her API requests now fail and other open same-origin widgets clear their displayed personal data. Comercio's separate browser remains signed in. Old CSRF values and the old session cookie cannot restore access.
6. Sign in again as the same user. Conversation history starts fresh. The browser's separate opaque recovery cookie can recover its own durable checkout receipt after fresh authentication, including after a backend restart. It cannot authenticate anyone by itself. A different signed-in customer cannot recover that receipt.
7. Disable Ana's **human** binding with the same `identity:bind` command plus `--disable`; reloading her assistant session must refuse access. Re-enable it with the original command. Test an unbound Cognito user if convenient; login must not silently select a fixture customer.
8. Let a short access token expire while the 30-minute application session remains active. Its next use refreshes credentials without changing customer. A rejected refresh requires sign-in again; it never falls back to a machine identity or automatically replays an order mutation.

Application sessions/tokens live only in backend memory and expire after 30 minutes. Backend restart requires fresh login. Cookies are HttpOnly; the login callback needs SameSite=Lax. This local HTTP lab does not set Secure cookies; authenticated HTTPS, Secure cookies and deployment session storage are part of the next workshop. Logout removes the local session and redirects to Cognito logout; it does not claim instantaneous revocation of previously issued JWTs elsewhere.

## 7. Automated checks and export

```sh
npm run check
npm test
npm run test:login
npm run test:login:browser
npm run test:identity
npm run test:agent
```

`test:login` uses an isolated SQL schema, synthetic authorization server with real RSA signatures, authorization codes/PKCE, the published MCPack validator, both gas worker runtimes, real Strands/application adapters and independent SQL assertions. It checks anonymous access, state/replay/browser binding, wrong claims/nonce/type/audience, unbound users, positive Ana/Comercio checkout and tracking, cross-user rejection, refresh isolation, logout, expiry and restart recovery. It does not contact Cognito or a model provider. `test:login:browser` uses installed Chrome/Chromium for the actual sign-in redirects, embedded widget, desktop/mobile layout and logout. Set `CHROME_BIN` if the executable is not found.

Export the native source with peripheral files in Forge while JWT mode is enabled. Stop Forge and prepare the extracted package as in Workshop 11. Copy `.jwt-lab/cognito-users.json` to the export's `jwt.json`, retain `GAS_IDENTITY_MODE=jwt` and the export-local Python interpreter, then run it on **5180**. The browser app stays unchanged. Repeat one login → quote → explicit confirmation → simulated delivery/tracking flow. Preserve the source commit SHA, archive hash and sanitized results for the article.

The human-login configuration intentionally keeps the actual MCP endpoint, token audience and discovery resource equal. If you choose another port, update both JSON resources, scope configuration/permissions in Cognito, and `--mcp-url` together. The Workshop 11 alternate-listener shortcut is not used here.

Acceptance requires the live Cognito UI rehearsal and independent export run, in addition to CI. Then proceed to temporary Terraform/AWS deployment and teardown. Leave no instances running. Public signup/approval, real payments, additional identity providers and chat-style improvements remain outside this workshop.

## Troubleshooting login

If Cognito returns to `/?login=failed`, the application could not establish its authenticated MCP session. The landing page should still render and offer sign-in. Earlier Workshop 12 code rejected that final redirect with `Abre esta demostración desde su dirección local.`: browsers preserve cross-site provenance through the entire Cognito redirect chain. Pull the current branch and restart the web process. The fix permits public top-level landing navigation; cross-site API requests, embedded cross-site pages and mutations remain blocked. The automated browser issuer now uses `127.0.0.1` while the app uses `localhost` to exercise a genuine cross-site return, including failed login and logout.

With `--trace`, the backend prints fixed diagnostic categories, never tokens, authorization codes, claims or raw exception bodies:

| Category | Next check |
| --- | --- |
| `CALLBACK_CHECK_FAILED` | Start a fresh login from the configured localhost origin; do not replay an old callback. |
| `TOKEN_EXCHANGE_OR_VALIDATION_FAILED` | Browser client, code grant/PKCE, callback, scopes, issuer, audience and token endpoint. |
| `TOKENS_VERIFIED` | The provider exchange and local signed-token checks succeeded. MCP session setup follows. |
| `MCP_HTTP_401` / `MCP_HTTP_403` | Forge's validator profile, allowed browser client, resource and required scopes. |
| `MCP_HTTP_500` | The MCP server returned an internal failure; inspect its project/catalog/runtime, independently of Cognito sign-in. |
| `MCP_CONNECT_FAILED` | MCP transport/initialization did not complete. A preceding HTTP category identifies a server response. |
| `MCP_PREFLIGHT_FAILED` | Connection succeeded; inspect tool/resource/prompt discovery and the enabled issuer + user `sub` + browser client binding. |
| `PREFLIGHT_TOOLS` / `PREFLIGHT_POLICY_*` / `PREFLIGHT_PROMPT_*` / `PREFLIGHT_PROFILE` | The check about to run. If preflight fails, the last such line identifies the step; it is not a success message. |
| `PROFILE_ERROR/IDENTITY_NOT_LINKED` | No enabled mapping matched the authenticated issuer, human user `sub` and browser client. Follow section 4; the old machine binding does not cover a person. |
| `PROFILE_ERROR/IDENTITY_MODE_MISMATCH` | The worker was started in local identity mode. Launch Forge with `GAS_IDENTITY_MODE=jwt`, then reload the project. |
| `PROFILE_ERROR/TOOL_OR_TRANSPORT_ERROR` | The profile call failed without a recognized business code. Check Forge diagnostics and database availability; no raw error is printed. |
| `PREFLIGHT_READY` | Tools, policy, prompt and current customer profile passed. |
| `CHECKOUT_CONNECT_FAILED` / `TRACKING_CONNECT_FAILED` | A separate application-owned MCP connection failed during setup. |
| `MCP_SESSION_SETUP_FAILED` | The overall setup failed; use the preceding category to locate the step. |
| `SESSION_READY` | Login and MCP setup completed. |

Forge's **Ready** source status proves its worker started; it does not prove every exposed MCP request succeeds. To isolate a Forge HTTP 500, stop Forge, then run the same pack and JWT validator from the gas repository on the same port:

```sh
npm run jwt:serve -- --config .jwt-lab/cognito-users.json
```

Keep the existing web command and JSON configuration unchanged, and start a fresh login. If standalone works, investigate Forge's exposed catalog/request path. If it also fails, use the new trace categories to check the shared validator, pack and customer bindings. Do not disable JWT to make login pass.

The Strands `MCPClient.stop...was never awaited` warning occurred during cleanup after failed initialization; it was not evidence of a bad Cognito password. The pinned SDK now has a narrow local lifecycle adapter covered by repeated HTTP 500 startup failures and normal MCP integration shutdown tests. No warnings are globally suppressed.

`TOKENS_VERIFIED` followed by `MCP_PREFLIGHT_FAILED` means authentication succeeded but the application did not establish a usable customer session. It deliberately does not set a login cookie until these checks pass, so clicking the assistant starts login again. This is not, by itself, evidence of a browser cookie persistence problem.

For a binding failure, use PgAdmin against the same database as Forge. Replace both placeholders locally; this query returns only the matched customer and enabled flag, not tokens or user attributes:

```sql
SELECT customer_id, enabled,
       client_id = 'REPLACE_BROWSER_APP_CLIENT_ID' AS browser_client_matches
FROM gas_demo.customer_identities
WHERE issuer = 'https://cognito-idp.us-east-1.amazonaws.com/REPLACE_POOL_ID'
  AND subject = 'REPLACE_ANA_USER_SUB';
```

Expect `customer-a`, `true`, `true` for the explicit Workshop 12 binding. No row means the user has not been mapped in this database. The section 4 binding command creates a missing mapping or re-enables an identical one, but intentionally refuses to reassign an existing mapping to a different client/customer. Do not edit the identity or grant a wildcard mapping to bypass a mismatch.

## References

- [Cognito app clients and grant types](https://docs.aws.amazon.com/cognito/latest/developerguide/user-pool-settings-client-apps.html)
- [Authorization endpoint, PKCE and resource binding](https://docs.aws.amazon.com/cognito/latest/developerguide/authorization-endpoint.html)
- [Token exchange and refresh](https://docs.aws.amazon.com/cognito/latest/developerguide/token-endpoint.html)
- [Cognito logout](https://docs.aws.amazon.com/cognito/latest/developerguide/logout-endpoint.html)
- [Fetch Metadata: redirect chains and Sec-Fetch-Site](https://www.w3.org/TR/fetch-metadata/)
