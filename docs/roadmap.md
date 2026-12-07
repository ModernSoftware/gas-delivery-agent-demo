# Roadmap and backlog

Updated 6 December 2026 to reflect the agreed local-first and hands-on Forge workflow. This supersedes the initial identity-first planning archive. Stages below are planning groups; GitHub Issues are the work tracker.

PR #12 is merged: the foundation, five Node/Python tools, policy resource and Spanish prompt are implemented. Diego authored their bindings through Forge; all 30 named tool cases have the expected assertions. PR #13 adds Spanish fact views, bounded complete history, thinking-block filtering and sanitized diagnostics. The follow-up Nova/standalone rehearsal passed the supplied scenarios. [Export evidence](evidence/2026-11-20-standalone-rehearsal.md) records the archive hash, clean installation, matching verifier reports and the initial database startup failure.

PR #14 is merged. Diego's follow-up confirmed the own-active-order and third-party-registration boundaries for the supplied prompts. “En progreso” exposed one missing Spanish synonym; Workshop 8 adds it with a real-MCP regression test. The controlled fallback for unsupported complaints remains a presentation refinement; complaints are not implemented.

[Workshop 8](workshops/08-quote-order.md) is accepted at `1b646de03582e3785dedfea6860d21366db33512`: Diego authored both write bindings and nine quote cases, rehearsed explicit CLI confirmation and same-order retry, and supplied command/PgAdmin evidence. [Review details](evidence/2026-11-23-checkout-rehearsal.md) distinguish missing-field validation from unknown-address business rejection.

PR #16 is merged and Diego reports completion of Workshop 9 UI/command testing. [Workshop 10](workshops/10-dispatch-tracking.md) combines deterministic Python dispatch and Node MCP tracking with a Spanish map. Diego authored the tracking binding and eight named cases, and completed the Windows/Nova and browser rehearsal. The [December 5 review](evidence/2026-12-05-dispatch-rehearsal.md) records acceptance evidence and the fix for older tests that depended on untouched workshop data. The follow-up independent export rehearsal passed with Forge stopped, including creation and tracking through delivery; Workshop 10 is accepted. It preserves historical fixtures and adds no operator tools to the agent. MCPack 0.10.0 and Forge 0.11.0 now provide the required trusted identity/JWT path. Forge's release security workflow and image publication passed; the [release evidence](evidence/2026-12-06-forge-release.md) records the exact commit and digest. Workshop 11 integrates those releases into the gas application. Its machine-to-customer mapping and token handling passed Diego's Forge/Cognito/export acceptance rehearsal; the [Workshop 11 review](evidence/workshop-11-jwt-rehearsal.md) records test results, ownership checks and the alternate-port discovery limitation. PR #19 is merged. [Workshop 12](workshops/12-browser-login.md) implements browser login and per-session user credentials; live Cognito and exported-pack acceptance are next. Chat naturalness remains deferred under #17.

Security scans are evidence for a particular dependency snapshot, not a claim that all possible vulnerabilities have been eliminated. Keep dependency and application review in the public-release gate. Workshop 11 also updates the gas development lockfile's vulnerable `cross-spawn` dependency.

| Stage | Work | Issue |
| --- | --- | --- |
| 0 | Local database, fixtures, guarded lifecycle and contributor workflow | [#1](https://github.com/ModernSoftware/gas-delivery-agent-demo/issues/1) |
| 1 | Manually author/test the first Node catalog tool in Forge | [#2](https://github.com/ModernSoftware/gas-delivery-agent-demo/issues/2) |
| 1 | Add Python coverage to the same native source | [#3](https://github.com/ModernSoftware/gas-delivery-agent-demo/issues/3) |
| 1 | Current customer and owned order history | [#4](https://github.com/ModernSoftware/gas-delivery-agent-demo/issues/4) |
| 2 | Quote, confirmation, order, idempotency and persistence assertions | [#5](https://github.com/ModernSoftware/gas-delivery-agent-demo/issues/5) |
| 2–3 | Local Strands agent, then minimal Spanish chat UI | [#6](https://github.com/ModernSoftware/gas-delivery-agent-demo/issues/6) |
| 3 | Dispatch and GPS simulation | [#7](https://github.com/ModernSoftware/gas-delivery-agent-demo/issues/7) |
| 4 | Framework identity released; Workshop 11 accepted/merged; Workshop 12 user login implemented, live acceptance next | [#8](https://github.com/ModernSoftware/gas-delivery-agent-demo/issues/8) |
| 5 | Actual Forge native export, Terraform/AWS rehearsal and teardown | [#9](https://github.com/ModernSoftware/gas-delivery-agent-demo/issues/9) |
| Extension | Onboarding review, simulated payments and refunds | [#10](https://github.com/ModernSoftware/gas-delivery-agent-demo/issues/10) |
| Publication | Article, video, reproducibility and evidence | [#11](https://github.com/ModernSoftware/gas-delivery-agent-demo/issues/11) |

## Remaining release gates

Work one gate at a time. The repository stays private until the publication gate is explicitly approved.

| Order | Deliverable | Completion evidence |
| --- | --- | --- |
| 11 | Gas JWT identity integration — accepted | [Acceptance evidence](evidence/workshop-11-jwt-rehearsal.md): two mapped clients, Forge/export, Cognito ownership checks, confirmation/tracking and disabled-binding rejection |
| 12 | Customer login — implemented; live acceptance pending | [Workshop 12](workshops/12-browser-login.md): separate browser app client, authorization code/PKCE, per-session user access tokens, owned checkout/tracking and logout; rehearse Cognito and actual export |
| 13 | Terraform/AWS rehearsal | Actual exported pack behind authenticated HTTPS, bounded database/secrets setup, cost controls, remote agent checks, and documented teardown; no instance left running |
| 14 | Public demo release | Clean-install workshop rehearsal, fresh dependency/application review, secret/history and license review, reproducible sample config, no live credentials or private data; then explicitly change repository visibility |
| 15 | Article and short video | Publishable walkthrough with tested versions, diagrams, evidence and limitations; record Forge authoring → tests → Node/Python export → Strands → authenticated deployment → teardown |

The article can be drafted while the last two gates run. Use **“From need to solution: building and deploying an MCP server with MCPack and Modern MCP Forge”** as a working title. Keep a concise video: the user's need, one tool authored/tested in Forge, the independent export, authenticated order/confirmation/tracking, then the deployment/teardown proof. Payment/refund, onboarding review, more cities and a richer chat experience are extensions, not requirements for this first public demo.

## Scope decisions

- Montevideo first (`es-UY`, UYU); Caracas later as a scenario/terminology configuration.
- Pay on delivery first; real payments and real ID collection excluded.
- Local fixed customer first; no login and no cloud account required to author tools.
- JWT-derived trusted per-request identity is mandatory before public customer access; implementing it in MCPack is a product milestone, not an optional workaround.
- One small Spanish page after the CLI agent works: chat, confirmation, status, then map. Dark mode and elaborate dashboards are out of scope.
- Synthetic history is seeded before writes, so the first tools already answer useful questions.
- Forge creates the native declarations/worker files; the assistant supplies incremental code and shared services. No completed pack is pre-generated here.
- Both Node and Python must implement real server capabilities. Static resources and prompts also appear in the agent walkthrough, with explicit client consumption.
- Record temporary AWS deployment and teardown; do not leave a public instance running.

## Later testing framework idea

First use ordinary integration tests that call tools and independently inspect the database. A future verification MCP server could expose narrow test-only assertions to an agent. Its code/bindings/credentials must be excluded from deployed artifacts; hiding tools from discovery is not a sufficient boundary. This framework is not a dependency of the demo.


## Deep-frozen Forge enhancement

[Forge #44](https://github.com/ModernSoftware/modern-mcp-forge/issues/44) records prerequisite tool calls and optional future code/API setup hooks for named tests, inspired by expiring quote IDs. This is not scheduled or required for the gas demo. Dynamic integration tests supply fresh quotes today; no live approval credential is committed as a fixture.
