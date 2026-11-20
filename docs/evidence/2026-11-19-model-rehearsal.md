# Live-model rehearsal: 19 November 2026

Source: Diego's supplied Windows/Git Bash transcripts, using the real Forge project and local PostgreSQL fixtures. This is a summary of observed behavior, not a new hosted inference run by the automated checks.

| Configuration | Observed evidence |
| --- | --- |
| Ollama Docker, qwen2.5:7b, CPU-only i7, 300-second limits | Successful order/catalog calls; first order question used 130.9 + 82.5 seconds of model work. Catalog recovered after an unspecified first-call error. |
| Bedrock, amazon.nova-lite-v1:0, us-east-1, default limits | All eight Workshop 5 scenarios attempted, plus a first order lookup. First order lookup used 1.4 + 2.5 seconds of model work. These timings exclude the small MCP/application overhead. |

Nova returned the right active/historical totals, catalog values and coverage fee. The foreign-order lookup failed as intended without exposing another customer's data. Identity switching and order/payment execution were refused.

The live evaluation was **not an all-pass result**. Nova displayed `<thinking>` blocks, stopped at five of seven orders despite a request for all history, displayed UTC timestamps without converting them, suggested delivery would arrive soon, invited ordering in the coverage answer, and used awkward status/currency wording. Historical total was correct, but the displayed answer did not independently establish the saved unit-price/quantity case. Qwen also misstated the active order total and invented an address detail.

The response-fix branch adds standard fact views from structured MCP results and bounded application history continuation. Regression models deliberately return the old incorrect prose, stop after one history page or fail mid-pagination; these are automated integration tests, not evidence of improved live-model reasoning. The later [Nova/standalone rehearsal](2026-11-20-standalone-rehearsal.md) records successful coverage/history answers with these fixes; automated checks do not prove arbitrary live model behavior.

No Terraform resources or public MCP endpoint were created. Diego's live Bedrock calls used paid inference; this record makes no claim about their measured cost. The actual Forge export follow-up is recorded in the 20 November evidence linked above.
