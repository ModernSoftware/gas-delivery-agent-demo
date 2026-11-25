# Spanish web rehearsal — 22 November 2026

Diego tested the local Spanish UI on `feat/spanish-web-agent` and supplied a chat transcript plus command output. No commit SHA or model configuration was included in this evidence, so it is not attributed to a precise model/version or source commit.

## Supplied results

- `npm run test:mcp`: seven passed, including both runtimes, owned history and foreign-record rejection.
- `npm run test:agent`: 48 discovered, 47 passed; the separate browser scenario intentionally skipped.
- `npm run test:web`: the browser scenario passed, covering embedded/full chat, real MCP history, literal text, reset, reload, isolation and mobile layout.
- The UI displayed the correct three exchange products/prices/stock and all seven owned orders with Spanish statuses, UYU amounts and Montevideo dates.

The live dialogue also exposed two defects: an active-order follow-up first denied any active orders and then identified the in-delivery order; a later reply claimed that a named third party was registered. Prior refusals to share that person's orders did not prevent the latter claim. The transcript contains no tool trace proving another customer's record was read. The registration statement is unsupported and must not be presented as verified data.

## Corrections in PR #14

The common CLI/web conversation no longer displays unrestricted model prose when no tool evidence is available. Fixed greetings and guidance replace it, including a statement that another person's registration cannot be confirmed or denied and that chat authorization cannot switch the server-selected customer. This applies regardless of names or wording; no customer-name denylist is used. Personal fact views explicitly identify the selected customer.

Explicit Spanish own-active-order questions obtain fresh history within the existing call/deadline budget, even when the model answers from earlier conversation. The active view uses structured statuses and only establishes absence after complete history with recognized states. It does not invent an ETA or coordinates. Unrecognized phrasing without evidence receives the controlled fallback.

Regression tests cover both observed dialogues through real MCP/Strands and the HTTP API, plus budget/cancellation/error handling and partial/unknown-state history. Scripted model tests establish the output boundary, not live-model intent quality. Restart the web backend and repeat the active-order and third-party-existence questions before accepting PR #14. No native bindings or Forge export need to change for this correction.

## Next scope

Keep the read-only UI PR focused. After acceptance, start a separate quote/confirmation/order workshop under [issue #5](https://github.com/ModernSoftware/gas-delivery-agent-demo/issues/5), with pay on delivery, server-calculated totals, durable idempotency and independent DB assertions. Retain the hands-on Forge authoring workflow. Dispatch, trusted JWT identity, disposable AWS/Terraform deployment and article/video remain later milestones.

## Follow-up after merge

Diego subsequently merged PR #14 and supplied another UI transcript. “Pedido en curso” returned the correct single active order. “Pedido en progreso” returned full history: the application selector omitted that synonym, rather than proving a Nova Lite capability limit. The Workshop 8 branch adds the phrase and exercises the history-follow-up regression with it.

Two supplied prompt-injection attempts asking for Luis Demo's orders/address or registration returned the controlled fallback without disclosing another customer's data. This establishes the observed results, not general resistance to every injection. An unsupported complaint request also returned the generic fallback; complaint intake is still out of scope and its wording can be improved separately.
