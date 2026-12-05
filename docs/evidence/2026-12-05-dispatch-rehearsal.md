# Workshop 10 review — December 5, 2026

Reviewed Diego's authored commit `dbe49d724149784cfc474fc46b3ac8b90e6a3592` on PR #18, the supplied Windows command transcript, and his report of stepping/running deliveries in the UI.

## Authored changes

The `get_order_tracking` Node binding correctly delegates to the scoped customer service. Its schema accepts an order or tracking number and rejects extra properties. Eight new Forge cases cover own historical lookup by both references, foreign lookup by both references, an unknown number, missing/invalid reference, and a forged customer field. Business errors assert both code and message. The historical result correctly has no simulated route.

Both GitHub CI runs on that commit passed. The supplied transcript also shows:

- Tracking preflight: six read tools, resource, prompt and profile, with no model call.
- Nova web checkout: a successful quote and subsequent order read; Diego reports assignment with `step` and delivery progress with `run`.
- Syntax/fixtures and seven root unit tests passed.
- Database invariants passed with five customers and 27 orders/items.
- Web checkout: seven passed, dedicated browser case skipped as expected.
- Dispatch/tracking: seven passed, dedicated browser case skipped as expected.
- Tracking browser: polling motion, replay, delivery, reload, mobile, ownership and historical fallback passed.
- All 47 authored Forge cases replayed through MCP. This replay does not execute Forge's validation-pointer UI.

## Verification failures and correction

The old MCP pagination assertion and five agent/web assertions depended on untouched shared fixtures. Successful purchases had increased Ana's history from seven to nine orders and reduced 13 kg stock from 12 to 10. The changed cursor was consistent with the extra orders. CI passed because its workshop database was freshly seeded.

The standalone-verifier test also attempted to decode stdout after verification had already returned failure. That caused the misleading `JSONDecodeError`; it was not a malformed MCP response.

`test:mcp`, `test:agent` and `test:web` now create independent seeded SQL schemas and temporary copies of the authored pack. They preserve tool contracts and bindings, varying only schema references and the Python interpreter. Cleanup removes their own temporary data. No reset of workshop orders, stock, checkout journals or simulation state is needed. A regression creates an order in a second pack and checks that both histories/stocks remain independent. CI also reruns baseline checks after changing workshop stock and verifies that the stock stays changed.

The verifier test checks its exit code before parsing JSON. The separate `agent/verify.py` command intentionally still checks the original seven-order baseline on the selected endpoint; it is not a verifier for arbitrary post-purchase history.

The mistyped `npm db:verify` and nonexistent `npm run db:agent` commands are not application defects. Their correct forms are `npm run db:verify` and `npm run test:agent`.

Local validation of this correction passed: eight MCP integration tests, 64 agent/API/unit checks (17 dedicated-scenario skips), seven tracking checks, seven root unit tests, syntax/fixtures and diff checks. No paid inference was used for the correction.

## Remaining acceptance and next milestone

The supplied transcript does not include the new tracking flow against an independently exported pack with Forge stopped. Keep that acceptance separate from repository CI and from earlier Workshop 6 export evidence. Record the source commit, archive hash and one assigned/moving/delivered order when it is completed.

Next is gas issue #8: trusted per-invocation identity in MCPack across Node/Python, tools/resources/prompts and concurrent calls, followed by Forge/export integration and Cognito mapping. The Forge audit findings tracked in ModernSoftware/modern-mcp-forge#43 remain part of that framework security gate before promoted releases or public AWS hosting.
