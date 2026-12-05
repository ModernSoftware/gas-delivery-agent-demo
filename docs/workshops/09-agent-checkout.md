# Workshop 9 — agent quotes and explicit web confirmation

Goal: ask the Strands agent for a quote, review the server's prices in Spanish, and create a fictitious order by pressing a separate confirmation button. Writing “sí” in chat never authorizes an order. Pay on delivery only; no money moves.

Workshop 8 is accepted at commit `1b646de03582e3785dedfea6860d21366db33512`. See [the evidence and review](../evidence/2026-11-23-checkout-rehearsal.md). This increment uses your existing seven Forge tools; there are no additional tool declarations to author.

## 1. Get the changes and check the pack

From the repository root, after committing your own work:

```sh
git fetch origin
git switch feat/agent-checkout
git pull --ff-only
npm ci --include=dev
npm ci --prefix gas-mcp-server/native/gas-delivery
uv sync --project agent --locked
npm run db:up
npm run db:migrate
npm run db:seed
npm run db:coverage-fixtures
npm run db:verify
npm run check
npm test
npm run test:checkout
npm run test:web-checkout
npm run test:web-checkout:browser
```

Use the native Python environment from Workshop 8, with its `requirements.txt` installed. The new checkout suites use a disposable SQL schema and freshly created quotes. They replay all 39 authored Forge cases through MCP and do not change your interactive orders/stock. The browser command uses installed Chrome/Chromium; set `CHROME_BIN` if discovery fails. All automated checks use scripted model events, with no paid inference.

`test:mcp`, `test:agent` and `test:web` use disposable seeded schemas and can run after manual purchases. The separate `agent/verify.py` command still checks the original seven-order baseline on its supplied endpoint. A reset is **not** required for this workshop or the npm tests and erases your orders and retry records.

Open the same project in Forge and **Reload files & restart sources**. Inspect the resource and prompt:

- `mcpack://gas-delivery/demo_policy`: version 2, `quotes: true`, `orderPlacement: true`, `confirmation: "application_only"`.
- `gas_delivery_assistant`: quote when the client exposes `quote_order`; never invoke `create_order`; a chat answer is not confirmation.
- Seven tools are still discoverable at the server. The web model receives only the five read tools plus `quote_order`.

The updated CLI and default web remain read-only and accept this policy; use `--checkout` explicitly to enable the new web flow. When testing the independent export, re-export the updated guidance and full `services/` directory, install its dependencies, and run it with the Workshop 8 environment. An old archive with policy version 1 cannot enable checkout.

## 2. Start the trusted web application

Keep the working Forge launch from Workshop 8. Its main worker needs `CHECKOUT_SECRET` and `CHECKOUT_PYTHON` in `inheritEnv`. In a **second terminal at the gas repository root**, run:

```sh
uv run --project agent --frozen --env-file .env python agent/web.py --checkout --mcp-url http://localhost:5173/mcp --provider bedrock --model amazon.nova-lite-v1:0 --region us-east-1 --trace
```

`--env-file .env` loads this repository's local settings for the web process. Do not copy the gas environment into the Forge repository. The web backend needs the **same** `CHECKOUT_SECRET` as the MCP worker; the Python path is only used by the native service's coverage helper. Keep using the same secret during recovery of a pending request.

For a standalone MCPack host, change only `--mcp-url` to `http://localhost:5174/mcp`. Ollama remains available with `--provider ollama --model qwen2.5:7b --question-timeout 300 --model-timeout 300`. Model selection affects quotation/tool selection, not the application approval boundary.

Open `http://localhost:8080` or `/chat`. No model is called on page opening. Asking questions uses the explicitly selected provider and can incur inference costs; pressing confirmation calls MCP directly, without a model call. All listeners remain on loopback.

## 3. Rehearse the purchase

1. Ask **“Cotiza un cambio de garrafa de acero de 13 kg para mi dirección address-a. Quiero una unidad.”** The model should call `quote_order`, using profile/catalog when needed. The application displays the structured quote, even if the model's prose claims it already ordered.
2. Review the card: saved address, zone, product/quantity, products **UYU 950,00**, delivery **UYU 150,00**, total **UYU 1.100,00**, cash on delivery, real-clock expiry. A quote does not reserve stock or create an order.
3. Write **“Sí, confirma el pedido.”** The card remains unconfirmed. There must be no receipt or stock deduction. The model cannot invoke `create_order` or obtain the signing secret.
4. Press **Confirmar pedido ficticio**. Expect a compact **Pedido ficticio registrado** receipt in the conversation, with the actual order ID, tracking number and verified total. **Ver detalles del pedido** expands it without creating or replaying an order. Order IDs need not start at 0026 if you kept previous work.
5. Ask for all your orders: the new reply appears below the receipt, and the input remains visible. Reload: the receipt stays beside its original quote turn when that turn is still in the session history. Ask for the order by ID and verify its stored prices and confirmed status using `get_order`.
6. Inspect SQL independently in PgAdmin (or psql), using the Workshop 8 queries with the actual order ID. Expect one request, item, event and reservation for a one-line basket, and one unit deducted. `npm run db:verify` should pass.

Quote expiry uses real time; persisted order/event dates still use the scenario's fixed `demoNow`. No ETA, live GPS, dispatch, payment collection, cancellation or refund is introduced here.

## 4. Rejection, replacement and recovery

| Exercise | Expected behavior |
| --- | --- |
| Continue chatting while a quote is pending | New replies appear below it; **Revisar cotización pendiente** returns to its confirmation controls without submitting anything |
| Continue chatting after creation | Receipt details collapse and scroll with the conversation; they do not reserve a permanent panel above later replies |
| Quote an unavailable SKU, excess quantity, foreign address or outside coverage | Controlled tool error; no new review card and no order |
| Request another quote before confirming | The new card replaces the old unconfirmed review; stale browser tabs cannot confirm the old one |
| Press **Descartar cotización** | Removes the review; no order and no stock deduction |
| Press **Reiniciar** with an unconfirmed quote | Discards that review and resets chat; existing orders stay unchanged |
| Let the quote expire | Confirmation is disabled; request a fresh quote and review it again |
| Price/coverage/stock changes after quoting | Native service rechecks at creation; rejection requires a fresh quote, never silent repricing |
| Open a separate/private browser | Separate review state; it cannot confirm the first browser's card |
| Lose the response after pressing confirmation | Do not start another purchase; reload and inspect the saved state |

The application writes the authorization to ignored `local-data/web-checkout.sqlite3` **before** sending `create_order`. If the outcome is unknown, the card shows **Recuperar solicitud confirmada** and blocks new chat/reset. Pressing it repeats the exact quote, idempotency key and signature. A committed order can be recovered after quote expiry without another stock deduction. The automated suite simulates losing the response after commit and restarting the backend, then proves there is only one order.

Restart with the same working directory (or `--checkout-db` path), MCP URL and server-selected customer. The existing browser cookie restores the durable review. A different URL, customer or browser cannot reuse it. The cookie is a local session capability, not login; it lasts 30 minutes and is refreshed by session bootstrap. Chat history itself remains in memory and disappears after backend restart. If the cookie is lost, preserve the journal and inspect the order/request in PgAdmin before any new purchase. This demo has no account-based recovery UI yet.

If recovery itself returns an error after an unknown outcome, the application keeps the unresolved state: that error cannot prove the earlier call did not commit. Check the original order/request and configuration before doing anything else. Do not delete the journal, reset PostgreSQL or rotate the signing secret to work around an unresolved request. Journal records include local approval credentials: keep them out of Git, screenshots, prompts and exports.

## 5. How the boundary works

The Strands client has six allowed tools, including `quote_order`. Its output supplies only a proposal. A separate application MCP client handles `create_order`; it is never registered with the model. The HTTP confirmation route accepts only an opaque review ID for the current browser session, requires the same-origin session/CSRF controls, refreshes server identity, and signs the stored quote. Browser input cannot provide prices, customer identity, retry keys or signatures.

The card and receipt use structured server data with plain-text DOM rendering. The SQLite journal records intent; PostgreSQL remains authoritative for the order and idempotency result. This is local demo authorization, not Cognito/JWT security. Public hosting still waits for trusted MCPack JWT identity propagation.

## 6. Share the rehearsal

Record `git rev-parse HEAD`, the test summaries, sanitized Spanish quote/receipt output, order ID, and whether the fresh export behaved the same with Forge stopped. Do not upload `.env`, the SQLite journal or Workshop 8 retry files. We still need your live Nova/Windows rehearsal; scripted tests do not prove live-model tool selection quality.

PR #15 (Workshop 8) is merged; PR #16 now targets `main`. Complete the remaining live scenarios and fresh export before merging it. The [November 25 rehearsal review](../evidence/2026-11-25-web-checkout-rehearsal.md) records the initial successful command runs and the receipt layout correction. Next planned slice is deterministic dispatch/status simulation (#7); JWT identity, Terraform deployment/teardown and the article remain on the roadmap.
