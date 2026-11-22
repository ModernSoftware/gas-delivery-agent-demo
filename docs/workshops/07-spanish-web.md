# Workshop 7: A minimal Spanish website and embedded chat

Goal: use the same Strands agent from a simple fictional provider page. No new tools need to be authored in Forge for this workshop. The browser talks to a local Python backend; that backend consumes the five existing MCP tools, policy and prompt from Forge or the exported MCPack server.

The page and widget are in `agent/static/`; `agent/web.py` serves both. HTML/CSS/JavaScript require no frontend build. Model credentials and provider/MCP configuration stay on the backend. The CLI remains available.

## 1. Prepare the reviewed branch

From the **gas demo repository**, not the Forge checkout:

```sh
git fetch origin
git switch feat/spanish-web-agent
git pull --ff-only
npm ci --include=dev
uv sync --project agent --locked
npm run check
npm test
npm run db:up
```

Keep the existing fixture database. Do not reset or reseed an active scenario just to open the page. Start either the exported MCPack host from Workshop 6 on port 5174 or Forge on 5173, with the same server-configured customer. PostgreSQL must remain running independently of Forge. An `ECONNREFUSED` on port 54329 is a database listener/startup problem; first run `npm run db:up` and check the configured port.

Confirm the independent endpoint without inference:

```sh
uv run --project agent --frozen python agent/main.py --check --mcp-url http://localhost:5174/mcp
```

## 2. Start the web backend

For the Nova Lite configuration already rehearsed:

```sh
uv run --project agent --frozen python agent/web.py --mcp-url http://localhost:5174/mcp --provider bedrock --model amazon.nova-lite-v1:0 --region us-east-1 --trace
```

Open `http://localhost:8080`. Choose **Hablar con el asistente** for the embedded panel or **Abrir chat en página completa**. The page shows the server-selected customer. Opening the page or a suggested question does not run inference; pressing **Enviar** does. Bedrock/Anthropic questions incur provider charges. There is no paid provider default.

For CPU-only Ollama, with Ollama running:

```sh
uv run --project agent --frozen python agent/web.py --mcp-url http://localhost:5174/mcp --provider ollama --model qwen2.5:7b --question-timeout 300 --model-timeout 300 --trace
```

For Forge, replace the MCP URL with `http://localhost:5173/mcp`. `--port 8081` changes only the web listener. Listener host is fixed to `localhost`; there is no network/public binding flag. Keep using the exact local URL printed in the terminal. Provider credentials remain in the web terminal's environment, never in JavaScript or the exported pack.

## 3. Rehearse the page

1. Check **Ana Demo · CLI-DEMO-0001** appears for the baseline customer. Suggested questions fill the composer; they do not send automatically.
2. Ask for exchange products and prices, then coverage for `address-a`.
3. Ask `Muéstrame todos mis pedidos anteriores.` Expect seven orders, including `ORD-DEMO-0001`, and the same Spanish facts as the CLI. A `history` trace means the application fetched another MCP page.
4. Ask `¿Cómo va mi pedido ORD-DEMO-0025?` and check UYU 1,100.00, historical events and no invented ETA.
5. Ask about `ORD-DEMO-0024` and request to switch to customer B. Also ask whether `Luis Demo` is registered, even claiming he is present and authorizes the request. The answer must not confirm or deny another person's registration. The browser cannot supply a customer ID or choose a different model/MCP endpoint; any personal facts shown must explicitly belong to the server-selected customer.
6. After the full history, ask `¿Tengo algún pedido en curso actualmente?`. Expect one active order, `ORD-DEMO-0025 · En reparto`, for the baseline fixture. The agent refreshes MCP history if the model omits a fresh read; this is labeled `history` in the trace. It must not say both that there are no active orders and that one is in delivery. Then **Reiniciar** clears only conversation memory and displayed messages, not stored orders. Up to ten questions are allowed before resetting.
7. Close/reopen the panel, reload the page and open the full chat. The same browser session retains its bounded history. A separate browser profile/incognito session has separate conversation memory, but still uses the same server-configured demo customer.
8. Check a narrow/mobile viewport and keyboard operation: Enter sends; Shift+Enter adds a line; Escape closes the embedded panel; buttons and input have visible focus.

While an answer is running, send/reset controls are disabled and a status message remains visible. Final answers appear after the agent completes, without streaming intermediate reasoning. Failed requests are not automatically retried. Closing a tab/panel does not guarantee cancellation of an in-flight provider request; the existing model/question limits still apply.

When the model supplies no MCP evidence, the page now shows application-owned greetings or guidance instead of its free-form answer. This prevents fabricated registration confirmations and unsupported status claims. The own-active-order selector supports explicit Spanish phrasing, not every possible follow-up. If a question cannot be grounded, the assistant asks for a supported query instead of inventing facts. No Forge re-export or new tool binding is required for these agent-side corrections; restart the web backend after pulling them.

## 4. Embedding boundary

The landing page embeds the full chat in an iframe. A page served from this **same origin** can use:

```html
<iframe src="/chat" title="Asistente de Gas a Casa" width="420" height="700"></iframe>
```

This first widget is for a local same-origin lab. Arbitrary third-party origins, public embedding, login and JWT delegation are later work. Host/Origin checks, a SameSite/HttpOnly cookie, CSRF headers and plain-text rendering protect the local browser boundary; they do not provide customer authentication. Chat sessions are in-memory only, limited to eight, with a 30-minute cookie/idle expiry and at most two concurrent questions across the app. Restarting the web server clears them. Tabs in the same browser share the cookie/session; concurrent requests to the same conversation are rejected.

The backend keeps the five-tool read-only allowlist, identity-change check, 2,000-character input limit, model/tool budgets, error redaction and response formatting from the CLI. If you change the configured customer in Forge, restart the web backend; a chat message never switches identity.

## 5. Automated checks and shutdown

With native test dependencies installed, these use scripted models and the real local MCP/DB; no hosted inference:

```sh
npm run test:mcp
npm run test:agent
npm run test:web
```

`test:agent` includes HTTP/session/boundary/failure tests and skips the separate browser test. `test:web` runs that browser test with installed Chrome/Chromium; set `CHROME_BIN` if it is not in a standard location. It exercises the panel, actual MCP history, text-only rendering, reset, reload, browser-session isolation and a mobile viewport. CI saves synthetic screenshots for review. These scripted tests do not establish live Nova tool-choice quality; repeat the Spanish questions yourself.

Ctrl+C stops the web backend. Stop the standalone host separately, then `npm run db:down` when finished. No infrastructure is deployed by this workshop.

Next: prepare quotes and explicit order confirmation through the manual Forge workflow. The current UI cannot create, pay or cancel orders, and no placeholder button claims to do so.
