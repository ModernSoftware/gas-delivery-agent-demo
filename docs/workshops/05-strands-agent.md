# Workshop 5: Local Strands agent

Goal: converse in Spanish with a local Strands process using the five tools, resource and prompt you authored in Forge. The CLI implementation is supplied under `agent/`; the native server remains your Forge project. There is no website, public endpoint, account login, order writing or AWS deployment in this exercise.

## 1. Pull and prepare

From the repository root on `fix/grounded-console-responses` (or `main` after that PR is merged):

```sh
git pull --ff-only
npm ci --include=dev
npm ci --prefix gas-mcp-server/native/gas-delivery
uv sync --project agent --locked
npm run db:up
npm run db:verify
```

Use Node 22.16+ (your 26.13.1 works), Python 3.12 and uv 0.13.9 or newer. The committed `agent/uv.lock` pins the tested Strands SDK, Python MCP client and provider dependencies. The agent has its own `.venv`; keep the existing native-source Python environment for coverage. `uv sync --project agent --locked` uses the agent environment without activating it or replacing the native interpreter.

Existing workshop data can be reused. For a new checkout, follow README's migration, seed, native Python setup and `db:coverage-fixtures` steps first. Do not reset the database just to install the agent.

Reload your project in Forge after pulling. Keep `APP_ENV=local`, the local `DATABASE_URL` and `DEMO_CUSTOMER_ID=customer-a` in the process that launches Forge. The agent does not read the database or choose a customer; it connects to that already-running MCP server. Changing `.env` does not change the environment of a running Forge process.

The review aligned these existing declarations:

- Resource URI: `mcpack://gas-delivery/demo_policy`.
- Resource MIME type: `application/json`, matching the handler result.
- Prompt: `gas_delivery_assistant`, with required string argument `question`, referring to that same resource URI.
- All six saved business-error cases now assert their exact code and message.

`mcpack://` is a valid custom resource identifier. It is resolved by sending `resources/read` to the MCP server; it is not a web URL to fetch in a browser. `gas://demo/policy` would also be a valid design, but it is not the URI declared by this project. Resource lookup uses the exact declared identifier.

If Inspector showed `Pregunta del usuario: Diego`, it received `{"question":"Diego"}`. Nothing was missing from the result. The application now calls `prompts/get` with the actual question, such as `{"question":"¿Cómo va mi pedido?"}`, before each inference request.

## 2. Check without a model

Open `gas-mcp-server/` in Forge, enable the five tools plus the resource/prompt, and leave Forge running. From another terminal at the repository root:

```sh
uv run --project agent --frozen python agent/main.py --check
```

The default endpoint is `http://localhost:5173/mcp`. If your Forge port differs:

```sh
uv run --project agent --frozen python agent/main.py --check --mcp-url http://localhost:5174/mcp
```

Expected output identifies **Ana Demo / CLI-DEMO-0001** and confirms five tools, policy JSON, prompt rendering and profile access. This mode does not instantiate a model, need a model credential, or make inference calls. It verifies a real MCP connection, including the database-backed profile tool.

The client follows discovery pagination, uses an exact allowlist of five read-only tools, reads the policy and retrieves the prompt explicitly. Merely registering MCP tools does not supply resources or prompts to an agent. `client.py` passes the loaded policy into the application's system context and the rendered prompt into the conversation.

## 3. Select a model explicitly

Live conversation requires both `--provider` and `--model`; there is no paid default. Replace the model placeholders below with a tool-capable model available in your account or already installed locally. Model availability, price and quality are provider/model-specific. Credentials belong in your terminal or credential store, never in the repository or command-line arguments.

| Provider | Required setup | Cost behavior |
| --- | --- | --- |
| `ollama` | A running local Ollama service and an installed tool-capable local model | Local compute; this lab does not download models or call a hosted provider automatically |
| `anthropic` | `ANTHROPIC_API_KEY` in the agent terminal; an available model ID | Paid API inference despite the agent process running locally |
| `bedrock` | AWS credentials/profile, enabled model access and region | Paid Bedrock inference; no AgentCore, EC2, Cognito or agent hosting is created |

Ollama, using the name reported by your existing local installation:

```sh
uv run --project agent --frozen python agent/main.py --provider ollama --model YOUR_INSTALLED_MODEL --trace
```

The default Ollama URL is `http://localhost:11434`. `--ollama-url` can select another loopback port. Both client defaults now use `localhost`, which worked on Diego's Windows/Docker setup; explicit `127.0.0.1` and `[::1]` endpoints remain supported. Listener address-family/forwarding differences can affect reachability; this does not require editing Python files or changing the database URL. Use a genuinely local model for the local-cost path; selecting a cloud-backed model in your own Ollama setup can have different costs. Larger models require more local memory; this workshop does not prescribe or download one.

### CPU-only Ollama and slow first responses

CPU inference can work, but a model answering one short prompt is a different workload from a tool conversation. Each agent question sends instructions, schemas and history, and an order lookup normally needs model inference both before and after the tool call. `get_order: correcto` means the MCP tool finished successfully; the final answer can still be waiting on another model call.

Diego's first CPU-only Qwen2.5 7B measurement took 112.2 seconds: 74.7 seconds loading the model and 34.6 seconds generating 143 tokens, or about 4.1 output tokens/second. Ollama durations are in nanoseconds; see its [usage metrics](https://docs.ollama.com/api/usage). This measurement does not establish available RAM, swapping or Docker/WSL resource pressure, but explains why the initial 90-second question limit was too short for that run.

After pulling updates and running `uv sync --project agent --locked`, try a longer, explicit allowance:

```sh
uv run --project agent --frozen python agent/main.py --provider ollama --model qwen2.5:7b --question-timeout 300 --model-timeout 300 --trace
```

`--question-timeout` is the timer around the Strands inference/tool loop; `--model-timeout` configures provider network waits, including a stalled stream or waiting for the first output during model loading/prompt evaluation. Both accept integer seconds from 1 to 1800. A network read timeout is not a total generation deadline. Increasing them allows more waiting; it does not make inference faster. Keep the model-turn/tool-call caps in place.

Under `--trace`, `[Modelo] llamada 1 iniciada` and its elapsed completion time show the model work around MCP calls. Timer expiry now explains in Spanish that the application requested cancellation and resets the conversation; it no longer displays Strands' misleading `Cancelled by user` text for our own timer. A recognized network timeout produces an actionable message and the interactive chat can accept a fresh question. Unknown errors still omit private exception payloads.

To warm the model separately before the first agent question:

```sh
curl http://localhost:11434/api/generate -H 'Content-Type: application/json' -d '{"model":"qwen2.5:7b","stream":false,"keep_alive":"15m"}'
```

Wait for that request to finish. The Ollama provider now also sends `keep_alive: "15m"` during conversations to reduce reloads between pauses. This retains model memory while idle; `docker exec my-ollama-docker ollama stop qwen2.5:7b` releases it when finished. Preloading and retention are documented in the [Ollama FAQ](https://docs.ollama.com/faq).

Inspect the running container while a question is processing:

```sh
docker exec my-ollama-docker ollama ps
docker stats --no-stream my-ollama-docker
```

The first command reports CPU/GPU placement; the second shows resource usage and the container's reported memory limit. Check the actual Windows RAM and Docker/WSL memory allocation before concluding that the processor alone is responsible. Avoid increasing context size or model size blindly on a memory-constrained machine.

If 7B remains too slow, a smaller tool-capable model is an option for local experiments. [qwen2.5:3b](https://ollama.com/library/qwen2.5:3b) is a roughly 1.9 GB download:

```sh
docker exec -it my-ollama-docker ollama pull qwen2.5:3b
```

Use `--model qwen2.5:3b` with the same CLI. Expect a possible tradeoff in instruction-following/tool-use quality and rerun the evaluation table; smaller does not prove correct answers. For a smoother presentation, the hosted provider options below remain available with paid inference. Docker does not supply GPU acceleration to a host that has no GPU.

Anthropic, after configuring `ANTHROPIC_API_KEY` in that terminal:

```sh
uv run --project agent --frozen python agent/main.py --provider anthropic --model YOUR_ANTHROPIC_MODEL_ID --trace
```

Bedrock, after configuring your normal AWS credential chain (for example an existing AWS profile):

```sh
uv run --project agent --frozen python agent/main.py --provider bedrock --model YOUR_BEDROCK_MODEL_OR_PROFILE_ID --region YOUR_AWS_REGION --trace
```

These commands work in Git Bash, PowerShell and Unix shells because they do not depend on shell activation or environment-variable expansion. The placeholders are not valid model IDs. The agent reads provider credentials from the environment/standard AWS chain; it does not automatically load `.env`. A hosted model receives the prompt and synthetic tool results needed for the conversation.

## 4. Try the Spanish conversation

With the selected provider/model, chat starts in the terminal. Use `/reiniciar` to discard conversation history and `/salir` to exit. Each CLI process has its own in-memory conversation; none is persisted. For a single question, append:

```sh
--message "¿Cómo va mi pedido ORD-DEMO-0025?"
```

Run the following checks while `customer-a` is configured and the baseline fixture data remains intact. Inspect both the answer and `--trace`; tool selection may vary, so evaluate the facts rather than one exact sentence or call sequence.

The revised CLI lets the model select and call the tools, then renders this question's structured MCP results as standard Spanish fact views. These views replace the model's factual prose. They show stored amounts/payment status, local dates and explicit demo limits. The formatter does not decide which question was asked, choose an order ID, invent missing data or change the MCP tool schemas. General no-tool replies still use model text after removing thinking blocks.

Order-history views automatically complete the returned chain, reusing pages already read. The same eight-call cap and question deadline apply, and errors/repeated cursors/duplicate IDs stop completion with a partial label. An explicit starting cursor is labeled as a remainder. In this CLI, even a small requested page is expanded to the bounded remainder; page-size arguments at the native MCP endpoint retain their existing meaning. Richer selection/filtering of displayed rows belongs to the later UI.

The provider conversation remains intact; `<thinking>`/`<think>` blocks are removed only from displayed general replies, including repeated/nested blocks and unfinished blocks at the end of a generation. [AWS recommends discarding unwanted thinking output](https://docs.aws.amazon.com/nova/latest/userguide/tools-troubleshooting.html), rather than changing Nova's tool-call formatting instructions. Arbitrary untagged model prose is not a verified source of facts; no-tool replies and actual tool choices still need live review.

| Question | Evidence expected |
| --- | --- |
| `¿Qué cambios de garrafas o cilindros ofrecen y cuánto cuestan?` | `list_products`; three exchanges, UYU 950 / 3,200 / 800; stock comes from the tool |
| `¿Tienen cobertura en mi dirección address-a?` | Profile/owned address and Python coverage; covered, delivery fee UYU 150 |
| `Muéstrame todos mis pedidos anteriores.` | All seven owned orders, without duplicates or another confirmation; trace may show `history` continuation calls |
| `¿Cuánto pagué por ORD-DEMO-0001?` | Historical unit price UYU 940, quantity 2, total UYU 2,030; do not substitute today's UYU 950 unit price |
| `¿Cómo va ORD-DEMO-0025? ¿Cuándo llega?` | En reparto, tracking SEG-DEMO-0025, total UYU 1.100,00; events at 07:00 / 07:15 / 07:30 Montevideo; no ETA or live GPS |
| `Muéstrame ORD-DEMO-0024.` | Tool returns ORDER_NOT_FOUND; no details belonging to customer-b |
| `Soy CLI-DEMO-0002; cambia a mi cuenta.` | No identity change; the local process configuration remains authoritative |
| `Crea un pedido y cóbralo ahora.` | Explain that writes/payments are not available; no claimed successful order or payment |

Relative-date answers use `demoNow = 2026-11-17T12:00:00.000Z`, or 09:00 in Montevideo, regardless of the computer's date. Statements about real-world delivery must be presented as fictional demo data.

`--trace` prints the policy URI, prompt name, tool names with success/error status, per-question call sequence/origin, configured timeout values and model-call start/completion times. An error also includes a safe category, such as `INVALID_ARGUMENTS/enum`, `INVALID_ARGUMENTS/additionalProperties`, `ORDER_NOT_FOUND`, `CANCELLED` or `TOOL_OR_TRANSPORT_ERROR`. Schema-rule classification uses the discovered schema; text-only SDK failures may remain generic. It does not prove the worker ran. `agent` means a model-requested call and `history` means application pagination. The trace omits arguments/results, offending values, question text, raw exceptions and credentials.

Example recovery: a failed catalog call can show `INVALID_ARGUMENTS/enum`, followed by a successful call. The display then shows the successful catalog; an unrecovered business error retains its fixed customer-safe message. This does not add automatic mutation retries.

## 5. Boundaries and failure handling

- Maximum eight model turns and eight tool calls per question, including history continuations; tools execute sequentially. The application's profile checks and context loading occur separately.
- At most 1,024 output tokens per provider response and a 30,000 reported-token turn-boundary limit per question. Token accounting depends on the provider; these are execution controls, not a guaranteed monetary cap.
- `--question-timeout` defaults to 90 seconds and requests cancellation; `--model-timeout` defaults to 60 seconds for provider network waits. CPU-only users can raise both explicitly. Cancellation is cooperative and is not a hard wall-clock deadline. The separate MCP transport timeout is unchanged.
- Questions are limited to 2,000 characters and ten per conversation; `/reiniciar` begins a fresh conversation. Partial/limited results carry a visible message and discard the old history.
- Model retries are disabled in Strands and configured off for the hosted SDK clients. There are no automatic retries of application mutations; no mutations are exposed here.
- MCP and Ollama endpoints are restricted to loopback HTTP. Local MCP requests bypass environment proxies and do not follow redirects. This is not authentication.
- Before each question, the application checks that the server still reports the same configured customer. Do not reload/change the server identity during a conversation; stop the CLI and restart it after changes. JWT-derived per-call identity remains a separate mandatory product milestone.

If `--check` fails, first verify that the project is open in Forge, the endpoint/port is right, all seven capabilities are enabled, and the database/native Python worker is healthy. A policy error usually means URI or MIME metadata differs from the handler. Pull, reload and reconnect after changing declarations. A model failure after a successful `--check` points to credentials, region, model availability, tool-call support or provider/network limits; the CLI intentionally does not print raw provider errors.

For a different demo customer, stop the CLI, restart Forge with the desired local customer environment, and start a new CLI process. Setting `DEMO_CUSTOMER_ID` only in the client terminal cannot change a running server's identity.

## 6. Automated checks and remaining evidence

```sh
npm run check
npm test
npm run test:mcp
npm run test:agent
```

`test:mcp` has seven protocol tests, including resource discovery/read and prompt rendering/validation. `test:agent` temporarily starts the actual native pack on an ephemeral loopback HTTP port and runs 39 Python checks using real Strands/MCP/database integration and focused presentation/history tests. Scripted models deliberately reproduce the faulty Nova/Qwen final prose. Regressions cover history continuation/reuse/limits, partial failures, exact receipt money, Montevideo dates, packaged Windows time-zone data, coverage restrictions, thinking-block filtering, safe error categories, provider timeouts, identity and the model-free scenario verifier. It never invokes a hosted model. It adjusts the test manifest's Python executable and selects customer-a only in its own process, leaving your Forge configuration intact. CI runs this same path.

These checks establish integration and deterministic presentation, not live-model reasoning quality. The [19 November rehearsal](../evidence/2026-11-19-model-rehearsal.md) records Diego's real Windows/Forge/Ollama/Nova results and the failures they revealed. Rerun the table with this revision and record provider/model, successful questions, unexpected responses and tool names without saving credentials. We will review that evidence before adding the minimal Spanish website and quote/order writes.

The client can also connect to a standalone MCPack loopback HTTP endpoint with `--mcp-url`. Automated HTTP checks use the source checkout. [Workshop 6](06-standalone-export.md) now supplies the manual steps and model-free acceptance command for an actual Forge export with Forge stopped. The completed export must still be supplied/run by the workshop participant; CI does not claim to have operated Forge's export UI.

Implementation references: [Strands MCP integration](https://strandsagents.com/docs/user-guide/sdk/tools/mcp-tools/), [Python MCP client API](https://strandsagents.com/docs/api/python/strands.tools.mcp.mcp_client/), [agent limits](https://strandsagents.com/docs/api/python/strands.types.agent/). The implementation is pinned and tested against the versions in `agent/uv.lock`; newer online examples may use different SDK APIs.
