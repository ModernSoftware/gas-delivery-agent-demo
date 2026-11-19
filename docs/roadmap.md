# Roadmap and backlog

Updated 19 November 2026 to reflect the agreed local-first and hands-on Forge workflow. This supersedes the initial identity-first planning archive. Stages below are planning groups; GitHub Issues are the work tracker.

The foundation, five Node/Python tools, policy resource and Spanish prompt are implemented in PR #12. Diego authored their bindings through Forge; all 30 named tool cases now have the expected assertions. Seven MCP integration tests cover both runtimes, history, identity scope and resource/prompt contracts. The local Strands CLI explicitly consumes all three capability types and has seventeen model-free checks over real MCP HTTP. Workshop 5 is the live-model/Forge rehearsal before the minimal website and order writes. Identity propagation remains a required later milestone.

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
