# Workshop 8 review — 23 November 2026

Reviewed remote head `1b646de03582e3785dedfea6860d21366db33512` on `feat/quote-order-workshop` (PR #15). Diego's changes add the two correct native bindings, required inherited environment names, and nine quote cases, bringing the authored suite to 39. The shared service wiring preserves his formatting and existing tools. No secret values were added to the manifest.

## Supplied evidence

- The terminal transcript shows explicit local confirmation creating `ORD-DEMO-0026`, tracking `SEG-DEMO-0026`, total UYU 1.100,00, followed by a saved-request retry returning the same order.
- Workshop 8 checkout integration checks pass (six scenarios plus their parent test). The user then deliberately resets fixtures and passes the seven MCP checks, 56 agent/API checks (one separate browser scenario skipped), and the Chrome browser scenario.
- PgAdmin is a valid independent SQL client. The screenshot shows the final query's single `order_requests` row for customer-a and order 0026. It does not show the preceding queries' item/event/reservation/stock results. Those invariants are covered by the automated independent SQL assertions; we do not infer unseen screenshot results.
- Both remote CI runs on this head passed: [PR run](https://github.com/ModernSoftware/gas-delivery-agent-demo/actions/runs/45280892663) and [push run](https://github.com/ModernSoftware/gas-delivery-agent-demo/actions/runs/45280881420).

## Test-case decisions

`quote-address-missing` omits `address_id` and expects input rejection at `/address_id`. That is a useful, correct schema case. Supplying `address_id: "missing"` is a distinct handler case returning `ADDRESS_NOT_FOUND`; it is covered by the integration suite. SKU `MISSING` is a third case returning `PRODUCT_UNAVAILABLE`. No correction is required to the omitted-field case; the workshop table now distinguishes them explicitly.

The duplicate-SKU case also supplies an outside address. It correctly fails duplicate-input validation first. Using address-a would isolate the intent more clearly, but the existing assertion is valid and was preserved.

Do not save a successful `create_order` case using a fixed live quote/token. Quotes expire, and successful creation consumes them. Ordinary dynamic integration tests already obtain fresh quotes, sign trusted confirmation, and verify persistence/retries. Static fabricated-input rejection tests are still possible. The proposed prerequisite/setup hooks are recorded as [Forge #44](https://github.com/ModernSoftware/modern-mcp-forge/issues/44), explicitly deep-frozen rather than added to this demo's critical path.

## Follow-up

Workshop 8 is accepted for the local native write milestone. Workshop 9 adds agent quotation and a separate web approval card, retaining the model/application boundary and durable retry behavior. Its isolated harness additionally replays all 39 authored cases against the actual source pack over MCP; it checks result assertions and rejection codes, but does not execute Forge's validation-path UI.

Live Nova/Windows web-checkout and a fresh independent export remain manual acceptance work in [Workshop 9](../workshops/09-agent-checkout.md). No AWS resources, identity login or payments were created in this review.
