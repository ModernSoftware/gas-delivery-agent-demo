# Roadmap and backlog

Updated 23 November 2026 to reflect the agreed local-first and hands-on Forge workflow. This supersedes the initial identity-first planning archive. Stages below are planning groups; GitHub Issues are the work tracker.

PR #12 is merged: the foundation, five Node/Python tools, policy resource and Spanish prompt are implemented. Diego authored their bindings through Forge; all 30 named tool cases have the expected assertions. PR #13 adds Spanish fact views, bounded complete history, thinking-block filtering and sanitized diagnostics. The follow-up Nova/standalone rehearsal passed the supplied scenarios. [Export evidence](evidence/2026-11-20-standalone-rehearsal.md) records the archive hash, clean installation, matching verifier reports and the initial database startup failure.

PR #14 is merged. Diego's follow-up confirmed the own-active-order and third-party-registration boundaries for the supplied prompts. “En progreso” exposed one missing Spanish synonym; Workshop 8 adds it with a real-MCP regression test. The controlled fallback for unsupported complaints remains a presentation refinement; complaints are not implemented.

[Workshop 8](workshops/08-quote-order.md) is accepted at `1b646de03582e3785dedfea6860d21366db33512`: Diego authored both write bindings and nine quote cases, rehearsed explicit CLI confirmation and same-order retry, and supplied command/PgAdmin evidence. [Review details](evidence/2026-11-23-checkout-rehearsal.md) distinguish missing-field validation from unknown-address business rejection.

PR #16 is merged and Diego reports completion of Workshop 9 UI/command testing. [Workshop 10](workshops/10-dispatch-tracking.md) combines deterministic Python dispatch and Node MCP tracking with a Spanish map. Diego authored the tracking binding and eight named cases, and completed the Windows/Nova and browser rehearsal. The [December 5 review](evidence/2026-12-05-dispatch-rehearsal.md) records acceptance evidence and the fix for older tests that depended on untouched workshop data. The follow-up independent export rehearsal passed with Forge stopped, including creation and tracking through delivery; Workshop 10 is accepted. It preserves historical fixtures and adds no operator tools to the agent. Once accepted, proceed to mandatory MCPack per-request identity, Forge integration and Cognito; review/resolve dependency and application security findings in that framework iteration before product releases or public AWS hosting. The latest inspected Forge workbench audit failed; its native-export audit and the latest MCPack dependency scan passed. Details and residual findings are tracked in Forge #43 and gas #8. Chat naturalness remains deferred under #17.

Forge's dependency audit follow-up is tracked in [Forge #43](https://github.com/ModernSoftware/modern-mcp-forge/issues/43), separately from the current gas feature work and before a new Forge release. Public AWS hosting still requires trusted JWT identity propagation in MCPack (#8); that mandatory product work cannot be postponed until after public deployment.

| Stage | Work | Issue |
| --- | --- | --- |
| 0 | Local database, fixtures, guarded lifecycle and contributor workflow | [#1](https://github.com/ModernSoftware/gas-delivery-agent-demo/issues/1) |
| 1 | Manually author/test the first Node catalog tool in Forge | [#2](https://github.com/ModernSoftware/gas-delivery-agent-demo/issues/2) |
| 1 | Add Python coverage to the same native source | [#3](https://github.com/ModernSoftware/gas-delivery-agent-demo/issues/3) |
| 1 | Current customer and owned order history | [#4](https://github.com/ModernSoftware/gas-delivery-agent-demo/issues/4) |
| 2 | Quote, confirmation, order, idempotency and persistence assertions | [#5](https://github.com/ModernSoftware/gas-delivery-agent-demo/issues/5) |
| 2–3 | Local Strands agent, then minimal Spanish chat UI | [#6](https://github.com/ModernSoftware/gas-delivery-agent-demo/issues/6) |
| 3 | Dispatch and GPS simulation | [#7](https://github.com/ModernSoftware/gas-delivery-agent-demo/issues/7) |
| 4 | Required MCPack identity propagation, then JWT/Cognito integration | [#8](https://github.com/ModernSoftware/gas-delivery-agent-demo/issues/8) |
| 5 | Actual Forge native export, Terraform/AWS rehearsal and teardown | [#9](https://github.com/ModernSoftware/gas-delivery-agent-demo/issues/9) |
| Extension | Onboarding review, simulated payments and refunds | [#10](https://github.com/ModernSoftware/gas-delivery-agent-demo/issues/10) |
| Publication | Article, video, reproducibility and evidence | [#11](https://github.com/ModernSoftware/gas-delivery-agent-demo/issues/11) |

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
