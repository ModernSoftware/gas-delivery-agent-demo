# Roadmap and backlog

Updated 19 November 2026 to reflect the agreed local-first and hands-on Forge workflow. This supersedes the initial identity-first planning archive. Stages below are planning groups; GitHub Issues are the work tracker.

PR #12 is merged: the foundation, five Node/Python tools, policy resource and Spanish prompt are implemented. Diego authored their bindings through Forge; all 30 named tool cases have the expected assertions. The Windows/Forge/Ollama and Bedrock Nova Lite rehearsals established the live integration and exposed answer defects. The follow-up adds deterministic Spanish fact views, complete bounded history, thinking-block filtering and sanitized diagnostic categories, with 39 model-free agent checks plus seven MCP tests. Workshop 5 must be rerun for the changed behavior. Identity propagation remains a required later milestone.

The next hands-on exercise is [Workshop 6](workshops/06-standalone-export.md): export the actual pack through Forge, include its service helper, install into an empty directory, stop Forge and verify the independent endpoint. `agent/verify.py` is ready to check either endpoint without inference. This brings forward only the local artifact-rehearsal portion of #9; public hosting, JWT and Terraform remain later. An assistant-created directory copy is not evidence of a Forge export. After this rehearsal, build the minimal Spanish page and then introduce quote/confirmation/order capabilities through the manual Forge workflow.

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
