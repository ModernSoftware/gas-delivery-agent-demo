# Workshop 11 acceptance — JWT customer identity

Workshop 11 is accepted for the local machine-to-customer demonstration. This review combines Diego's Windows/Git Bash command transcript, Cognito rehearsal report, exported-pack report and tracking screenshot with the existing automated checks on PR #19. It does not establish browser customer login or public deployment readiness.

## Supplied command results

| Command | Reported result |
| --- | --- |
| `npm run test:identity` | Six Python tests passed, plus the signed-JWT MCP harness and independent SQL assertions |
| `npm run test:mcp` | Eight tests passed |
| `npm run test:checkout` | Seven reported tests passed, including the parent suite |
| `npm run test:web-checkout` | Seven passed; one dedicated browser test intentionally skipped |
| `npm run test:agent` | 89 discovered: 69 passed and 20 dedicated-scenario tests intentionally skipped |
| `npm run test:tracking` | Seven passed; one dedicated browser test intentionally skipped |

The web-checkout and tracking runs also replayed all 47 authored Forge cases through MCP. That replay does not exercise Forge's validation-pointer UI. The dedicated identity, checkout and tracking suites cover their corresponding skips in the general agent run; browser checks have separate commands.

[CI run 47722969826](https://github.com/ModernSoftware/gas-delivery-agent-demo/actions/runs/47722969826) passed on code commit `cb710fa5cb774cb27ebdf2561628306b9871f799`, including the Chrome rehearsals, database migration/reapply/reset checks and Node dependency audits. Automated agent checks use scripted models; they do not make Nova or Cognito requests. The supplied manual transcript does not include `git rev-parse HEAD`, so its exact checkout is not asserted to be that commit.

## Live behavior

- With local issuer credentials for agent-b, the trace shows an ownership rejection followed later by successful profile, catalog and `quote_order` calls. Comercio can prepare its own quote after an earlier refusal involving another customer's order. The transcript does not contain the corresponding user questions, so it does not establish which natural-language wording produced each call.
- Disabling agent-a's database identity binding caused web startup to fail while obtaining the profile. Re-enabling the same binding allowed startup. No fallback to the fixed demo customer is shown.
- Diego bound the real Cognito machine client to customer-a and ran the Nova-backed web agent. He reports that Ana could read her `ORD-DEMO-0060` and could not read Comercio's `ORD-DEMO-0061`; the trace contains the expected `ORDER_NOT_FOUND` errors and successful own-order call.
- The tracking screenshot identifies Ana, queries `ORD-DEMO-0061`, and displays “No se encontró ese pedido entre tus pedidos.” No foreign route, coordinates or delivery details are displayed. The ownership rejection deliberately does not confirm whether an inaccessible order exists.
- The exported package's supplied `start` and `start:jwt` scripts both require `--jwt-config jwt.json`. Diego reports the independent pack worked on port 5190 after setting `MCPACK_MCP_URL` to that endpoint. This is user-reported runtime acceptance; no export archive hash or full exported `jwt.json` was supplied in this review. The scripts alone are not proof of every negative authentication case.

The automated JWT suite additionally verifies positive purchases for both Ana and Comercio, explicit confirmation, idempotent replay, own tracking, cross-customer rejection and persisted customer/address/stock facts. The manual order numbers are mutable workshop data, not new fixed fixtures.

## Listener address and protected resource

`MCPACK_MCP_URL` and the agent's `--mcp-url` must match the actual MCP endpoint. A preconfigured client can reach this same local lab on `http://localhost:5190/mcp` while its Cognito validator retains the configured resource and resource-specific scope from port 5180. In MCPack 0.10.0's `cognito-m2m` profile, access is checked against the configured issuer, allowed client, signed claims and required resource scopes; the listener port is not compared to the resource URL.

This does not demonstrate automatic authorization discovery on the alternate port: the bearer challenge and metadata still advertise URLs derived from `jwt.json.resource`. Keep the documented 5180 setup for aligned discovery testing. For the eventual deployment, choose the intended HTTPS resource URL and align metadata, client settings and IdP scopes with it; do not change only the validator resource while retaining scopes for another resource.

## Decision and remaining gates

No blocking failure appears in the supplied results. Workshop 11 acceptance is complete, and PR #19 is ready for merge after its required checks pass. Preserve a commit SHA and archive hash during the final publication rehearsal to make that artifact reproducible.

Next is customer browser login/delegation: a browser session must establish its own trusted customer identity. Today's web process uses one configured machine credential for all its browser sessions. Keep the local M2M lab as a separate supported path. Then complete the authenticated HTTPS Terraform/AWS rehearsal and teardown, the public-release review, and the article/video. Broader conversational refinements remain tracked separately.
