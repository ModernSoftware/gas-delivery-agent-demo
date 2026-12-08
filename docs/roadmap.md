# Roadmap and backlog

Updated 8 December 2026 to reflect the agreed local-first and hands-on Forge workflow. This supersedes the initial identity-first planning archive. Stages below are planning groups; GitHub Issues are the work tracker.

PR #12 is merged: the foundation, five Node/Python tools, policy resource and Spanish prompt are implemented. Diego authored their bindings through Forge; all 30 named tool cases have the expected assertions. PR #13 adds Spanish fact views, bounded complete history, thinking-block filtering and sanitized diagnostics. The follow-up Nova/standalone rehearsal passed the supplied scenarios. [Export evidence](evidence/2026-11-20-standalone-rehearsal.md) records the archive hash, clean installation, matching verifier reports and the initial database startup failure.

PR #14 is merged. Diego's follow-up confirmed the own-active-order and third-party-registration boundaries for the supplied prompts. “En progreso” exposed one missing Spanish synonym; Workshop 8 adds it with a real-MCP regression test. The controlled fallback for unsupported complaints remains a presentation refinement; complaints are not implemented.

[Workshop 8](workshops/08-quote-order.md) is accepted at `1b646de03582e3785dedfea6860d21366db33512`: Diego authored both write bindings and nine quote cases, rehearsed explicit CLI confirmation and same-order retry, and supplied command/PgAdmin evidence. [Review details](evidence/2026-11-23-checkout-rehearsal.md) distinguish missing-field validation from unknown-address business rejection.

PR #16 is merged and Diego reports completion of Workshop 9 UI/command testing. [Workshop 10](workshops/10-dispatch-tracking.md) combines deterministic Python dispatch and Node MCP tracking with a Spanish map. Diego authored the tracking binding and eight named cases, and completed the Windows/Nova and browser rehearsal. The [December 5 review](evidence/2026-12-05-dispatch-rehearsal.md) records acceptance evidence and the fix for older tests that depended on untouched workshop data. The follow-up independent export rehearsal passed with Forge stopped, including creation and tracking through delivery; Workshop 10 is accepted. It preserves historical fixtures and adds no operator tools to the agent. MCPack 0.10.0 and Forge 0.11.0 now provide the required trusted identity/JWT path. Forge's release security workflow and image publication passed; the [release evidence](evidence/2026-12-06-forge-release.md) records the exact commit and digest. Workshop 11 integrates those releases into the gas application. Its machine-to-customer mapping and token handling passed Diego's Forge/Cognito/export acceptance rehearsal; the [Workshop 11 review](evidence/workshop-11-jwt-rehearsal.md) records test results, ownership checks and the alternate-port discovery limitation. PR #19 is merged. [Workshop 12](workshops/12-browser-login.md) implements browser login and per-session user credentials. Diego's live Cognito identity/ownership rehearsal is accepted; the final human-login export flow is part of the deployment rehearsal. Chat naturalness remains deferred under #17.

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
| 4 | Framework identity released; Workshop 11 merged; Workshop 12 live user identity/ownership accepted | [#8](https://github.com/ModernSoftware/gas-delivery-agent-demo/issues/8) |
| 5 | Actual Forge native export, Terraform/AWS rehearsal and teardown | [#9](https://github.com/ModernSoftware/gas-delivery-agent-demo/issues/9) |
| Extension | Onboarding review, simulated payments and refunds | [#10](https://github.com/ModernSoftware/gas-delivery-agent-demo/issues/10) |
| Publication | Article, video, reproducibility and evidence | [#11](https://github.com/ModernSoftware/gas-delivery-agent-demo/issues/11) |

## Remaining release gates

Work one gate at a time. The repository stays private until the publication gate is explicitly approved. Diego's [live Cognito rehearsal](evidence/workshop-12-browser-login-rehearsal.md) confirms Ana's own history, Comercio's own history and Comercio's rejection when requesting Ana's orders. This is sufficient to move from local login development into deployment work; further UI/authentication features are not a dependency. Fold the final human-login export check into the deployment rehearsal rather than opening another refinement milestone.

| Order | Deliverable | Completion evidence |
| --- | --- | --- |
| 11 | Gas JWT identity integration — accepted | [Acceptance evidence](evidence/workshop-11-jwt-rehearsal.md): two mapped clients, Forge/export, Cognito ownership checks, confirmation/tracking and disabled-binding rejection |
| 12 | Customer login — local identity/ownership rehearsal accepted | [Workshop 12 evidence](evidence/workshop-12-browser-login-rehearsal.md): live Cognito sign-in and ownership checks plus automated checkout/tracking/logout coverage; final human-login export flow joins gate 13 |
| 13 | Terraform/AWS rehearsal — remote flow demonstrated | [8 December evidence](evidence/2026-12-08-aws-rehearsal.md): Ana order/tracking and Comercio denial work on the repaired AWS deployment; both fixes pass fresh-container CI. Terraform teardown and the separate secret-deletion command are recorded; a short unpatched AWS repetition remains before publication |
| 14 | Public demo release | Clean-install workshop rehearsal, fresh dependency/application review, secret/history and license review, reproducible sample config, no live credentials or private data; then explicitly change repository visibility |
| 15 | Article and short video | Publishable walkthrough with tested versions, diagrams, evidence and limitations; record Forge authoring → tests → Node/Python export → Strands → authenticated deployment → teardown |

The [first article draft](publication/article.md) and [publication plan](publication/README.md) are prepared for editorial review while the last two gates run. Keep a concise video: the user's need, one tool authored/tested in Forge, the independent export, authenticated order/confirmation/tracking, then the deployment/teardown proof. Payment/refund, onboarding review, more cities and a richer chat experience are extensions, not requirements for this first public demo.

### Workshop 13 scope

Implementation is available in [Workshop 13](workshops/13-aws-rehearsal.md): actual Forge export → mixed container → one disposable EC2 host, private PostgreSQL, public HTTPS/JWT, local user UI, cost/stop controls and teardown. The hostname remains an operator choice inside an existing Route 53 zone. Diego's [8 December AWS rehearsal](evidence/2026-12-08-aws-rehearsal.md) demonstrates order/tracking and customer isolation after two deployment repairs. Both repairs are committed and pass fresh-container CI. PR #21 is merged. The supplied follow-up transcript records all 18 Terraform resources destroyed, an empty state list and the separate secret-deletion command returning without an error. An account-wide residual-resource/billing check is not supplied; keep the fresh unpatched rehearsal open under #9. Complete one short deployment from newly prepared artifacts without hotfixes before public publication, preferably while capturing the video. Article drafting and publication review can proceed meanwhile; no new product features are required. Use the [evidence template](evidence/workshop-13-aws-template.md) to retain the distinction between live and automated checks.

The required cloud deliverable is the **exported Node/Python MCP server on AWS**, consumed by the existing agent. The web/Strands process may remain local for this first rehearsal, as originally agreed; hosting the UI publicly is optional. That keeps the showcase focused on Forge authoring/testing/export and MCPack's independent runtime and trusted identity.

1. Build a versioned container from the actual Forge export, including helper files and both language dependencies. Record repository/exporter commits, archive hash and image digest. Verify the human-login flow against it with Forge stopped.
2. Add an explicit deployment configuration for the cloud pack and remote HTTPS MCP client. The current agent URL checks, browser config and worker environment/database checks deliberately target local development; do not turn the local-only commands into unrestricted public launchers. Align the deployed resource URL, Cognito audience/scope, client configuration and discovery metadata. Keep operator provisioning and dispatch controls out of the model's tool catalog.
3. Prepare Terraform, the selected account/region/domain/TLS layout and an itemized cost/teardown plan before creating resources. Keep database ports private, supply application secrets at runtime, protect Terraform state and retain the existing human confirmation requirement. If UI hosting is added, its HTTPS origin, callback/logout URLs, Secure cookies and session lifecycle must be configured as part of that deployment.
4. Run one recorded cloud acceptance sequence: Ana login, quote, explicit confirmation, persisted order, dispatch and delivery tracking; Comercio's own data and rejection of Ana's data; unauthenticated access rejected. Check restart durability and same-request retry without duplicate orders. No new product/UI features are required.
5. Save sanitized evidence and recording material, destroy temporary infrastructure and inventory residual billable resources. Retain only explicitly chosen reusable artifacts. Complete the publication review before changing repository visibility, then publish the article/video.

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
