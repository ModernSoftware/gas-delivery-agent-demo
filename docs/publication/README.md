# Article and video preparation

Status: first editorial draft, 8 December 2026. The repository remains private. Nothing in this directory publishes to Medium or changes repository visibility.

Read [the article](article.md) as a narrative written in Diego's voice. It is not a replacement for the workshops. Technical commands, infrastructure details and full acceptance records stay in the linked repository documentation.

## Editorial direction

**Audience:** developers who understand APIs and want a concrete example of authoring, testing and deploying MCP capabilities. Define roles through the example instead of assuming familiarity with either Modern Software product.

**Promise:** follow a familiar request from business rules to an independently running server. Forge's manual authoring/test cycle and MCPack's exported runtime carry the story. The model, map, language and authentication choices explain the engineering behind it.

**Length:** one article, approximately 2,000–2,300 words, roughly 9–11 minutes depending on reading speed. Keep detailed schemas, provider configuration, dependency lists and deployment repairs in linked workshops. A standalone JWT tutorial could follow later; this article does not need to become a series to be understandable.

**Title:** “From Need to Solution: Building an MCP Server with Forge and MCPack.” The subtitle supplies the gas-delivery and AWS context. An alternate, more concrete headline is “From a Gas Refill Request to an MCP Server on AWS.”

**Terminology:** write “tested behavior preserved across Forge and standalone execution,” not “guaranteed identical behavior,” “production certified,” or “zero security risks.” The agent/backend stays local during the AWS rehearsal. The cloud model and cloud MCP server are separate parts of the system.

## Visuals to add before Medium publication

Use three or four purposeful visuals rather than a screenshot for every workshop. Capture only synthetic data and exclude account IDs, personal email addresses, tokens, secrets and browser/session details.

| Position | Visual | What the reader should learn |
| --- | --- | --- |
| Forge section | Actual tool definition/handler and a named passing/failing test, with a readable crop | This is a concrete development workflow, not only a chat demo |
| Export section | Compact authoring/runtime diagram plus a standalone terminal with Forge stopped | Forge is the workbench; MCPack runs the exported pack |
| Identity section | Ana's order beside Comercio's denial, using synthetic customer labels | Verified identity reaches the business boundary |
| AWS ending, if space permits | Simulated tracking screen and a short teardown result | Delivery is fictional, remote execution and cleanup are real |

The supplied December 8 tracking/isolation images can inform the third/fourth visuals. They show the order in transit, not its final delivered state. Capture the Forge authoring visual separately. Do not reuse AWS-console screenshots containing personal/account information. Review screenshots before committing them to a future public repository.

Suggested diagram source (render to an image for Medium; GitHub renders Mermaid):

```mermaid
flowchart TD
  F["Forge: author and test"] -->|"Native export"| P["Exported Node and Python pack"]
  P --> R["MCPack on AWS: HTTPS and JWT"]
  A["Local Strands application"] -->|"Authenticated MCP calls"| R
  A --> M["Selected model provider"]
  R --> D["Private PostgreSQL"]
```

This is an authoring/deployment overview, not a token-flow diagram. The handler languages are inside the exported pack, and the runtime executes them. The browser UI is served by the local application. Cognito and explicit confirmation are explained in prose rather than crowded into this image.

## Claim and source map

| Article claim | First-party evidence or implementation |
| --- | --- |
| Hands-on Forge authoring and named cases | [Workshop 1](../workshops/01-list-products.md), [Workshop 2](../workshops/02-check-serviceability.md), committed `gas-mcp-server/` project |
| Eight tools; resource and prompt | [Native manifest](../../gas-mcp-server/native/gas-delivery/mcpack.json), [guidance workshop](../workshops/04-agent-guidance.md) |
| Model timings and early factual problems | [19 November model record](../evidence/2026-11-19-model-rehearsal.md); timings are individual rehearsals, not a controlled benchmark |
| Matching five-tool export verification | [20 November export record](../evidence/2026-11-20-standalone-rehearsal.md); distinguish this early milestone from today's eight-tool pack |
| Standalone checkout/tracking with Forge stopped | [Roadmap acceptance](../roadmap.md), [Workshop 10](../workshops/10-dispatch-tracking.md); later user-reported acceptance |
| Spanish synonyms, structured replies and model boundaries | [Architecture](../architecture.md), [roadmap](../roadmap.md), [deferred chat refinement #17](https://github.com/ModernSoftware/gas-delivery-agent-demo/issues/17) |
| Explicit confirmation and persistence | [Workshop 8](../workshops/08-quote-order.md), [Workshop 9](../workshops/09-agent-checkout.md) |
| Simulated map, operator controls and no inference while polling | [Workshop 10](../workshops/10-dispatch-tracking.md), [architecture](../architecture.md) |
| MCPack 0.10.0 and Forge 0.11.0 capabilities | [MCPack release](https://github.com/ModernSoftware/mcpack/releases/tag/v0.10.0), [Forge release](https://github.com/ModernSoftware/modern-mcp-forge/releases/tag/v0.11.0) |
| Distinct machine and human identity flows | [ADR 002](../decisions/002-jwt-machine-identity.md), [ADR 003](../decisions/003-browser-user-identity.md), [browser acceptance](../evidence/workshop-12-browser-login-rehearsal.md) |
| Remote workflow, repairs, CI scope and teardown | [8 December AWS record](../evidence/2026-12-08-aws-rehearsal.md) |

Release pages were checked during drafting: both tags are published, not draft releases. These links document release scope; this editorial check is not a new package/image security audit. The configured Strands dependency is pinned in [the agent project](../../agent/pyproject.toml).

Do not insert a measured total AWS cost: no billing report has been supplied. Workshop estimates and actual billed costs must remain distinct. Do not publish the raw deployment transcript, local Terraform state, environment files or runtime configuration containing real account details.

## Finish one step at a time

1. Diego reviews the article's voice, emphasis and length. Add the selected visuals and retain the explicit fictional-data labels.
2. Perform one short fresh Workshop 13 rehearsal using newly prepared/exported/built artifacts from the reviewed revision, without recovery patches. Capture ordinary binding, checkout, tracking, ownership rejection and teardown. Record final delivered state and the remaining live recovery/session checks if claiming them. The current article explicitly identifies this pending check; update it only when evidence exists.
3. Complete the existing public-release gate: fresh-clone instructions, dependency/application review, secret and git-history review, licenses and safe sample configuration. Confirm residual cleanup for the temporary deployment; the supplied transcript establishes Terraform teardown and the separate secret-delete invocation, not an account-wide billing/resource audit.
4. Record a tested commit and export/image hashes in the evidence record. Make the repository public when Diego chooses, check all article links as an anonymous reader, then publish the approved article to Medium. No continuously running demo endpoint is required.
5. Record the short video from the accepted story. Video editing is optional for the article launch; an unedited acceptance capture can be collected during step 2 without delaying writing.

Avoid adding UI polish, new model providers, real mapping, payment/refund workflows or test-editor enhancements to this launch. They remain useful follow-ups.

## Video concept for later

A 3–4 minute Spanish walkthrough with English captions can reuse the article's one-request story. Suggested beats:

| Approximate time | Screen and message |
| --- | --- |
| 0:00–0:20 | Ask for a 13 kg refill; establish the fictional provider and the developer problem |
| 0:20–1:15 | Author/edit one real tool in Forge, run a passing and failing case, point out the Python coverage tool and policy/prompt |
| 1:15–1:50 | Export, stop Forge, start the independent MCPack server; show the verifier result |
| 1:50–2:45 | Sign in as Ana, quote, explicitly confirm and advance simulated tracking; sign in as Comercio and show the denial |
| 2:45–3:30 | Show the AWS endpoint/configuration without secrets, distinguish the local UI, then show teardown and the repository/workshop links |

These timings are an editing target, not a recording of real execution duration. Label cuts/time compression. Never present simulated driver motion as live GPS or imply a local address-bar URL proves the MCP endpoint location. The strongest closing proof is the independently running authenticated pack, followed by cleanup.
