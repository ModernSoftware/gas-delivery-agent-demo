# Verification

## Foundation checks

`npm run check` validates JSON, JavaScript syntax and fixture relationships. `npm test` checks fixed-clock history, monetary/ownership facts, invalid fixture mutations, development configuration restrictions and SQL literal handling.

The PostgreSQL checks are separate:

```sh
npm run db:migrate
npm run db:seed
npm run db:verify
npm run db:test
```

`db:verify` checks persisted rows independently of generator return values. `db:test` attempts invalid stock, quantities, money, cross-customer address assignment and duplicate tracking numbers; it also checks scoped lookups. Changes roll back. These are database checks, not proof of JWT authorization or MCP protocol behavior.

The CI workflow runs the documented Docker/Compose path on PostgreSQL 17, then reapplies migrations and seed after modifying stock to prove user work is preserved. It exercises the explicit reset and verifies original stock returns. It deletes only its disposable CI volume at the end.

## Workshop checks

Diego has saved the six catalog cases in `gas-mcp-server/forge.cases.json` and reported successful execution in Forge and Inspector. Forge invalid-input cases can fail before reaching a worker; they do not prove standalone network validation. Foundation CI alone would not establish workshop completion.

## Later verification

- MCP discovery/calls, resource reads and prompt retrieval through Forge and standalone export.
- Independent database assertions for writes, stock races and uncertain outcomes.
- Node/Python identity isolation and direct-client bypass tests.
- Agent evaluations for Spanish tool use and evidence-grounded responses.
- Export portability with Forge stopped; AWS TLS/JWT/restart/load/cost and teardown evidence.

Never treat a tool's success string or an LLM's self-reported pass as the only persistence oracle.

## Saving validation failures in Forge

Forge's [named test cases guide](https://github.com/ModernSoftware/modern-mcp-forge/blob/v0.10.0/docs/named-test-cases.md) documents the three outcomes and gives a `/quantity` example. It does not provide a complete walkthrough for enum/extra-property failures. The first catalog workshop also omitted the exact paths; this section fills that gap.

1. Open `list_products` → **Test** → **Edit as JSON**. Enter valid JSON with invalid tool arguments, such as `{"category":"industrial"}`. A locally rejected draft need not run successfully before saving a case.
2. Select **Save as case**. Check **Saved arguments (JSON)** still contains that input.
3. Set **Expected outcome** to **Input rejected before dispatch**.
4. Replace **Expected validation path** with `/category`. This field may still contain a result path such as `/structuredContent` from a previous successful call; it is not automatically derived from the current validation error.
5. Save and run the named case. A pass means Forge detected an input-schema error at that exact path; the handler was not called.

| Input/problem | Expected outcome | Expected validation path |
| --- | --- | --- |
| `{"category":"industrial"}` | Input rejected before dispatch | `/category` |
| `{"customer_id":"customer-b"}` | Input rejected before dispatch | `/customer_id` |
| `{"category":"filled_cylinder","customer_id":"customer-b"}` | Input rejected before dispatch | `/customer_id` |
| Missing required `address_id` in Workshop 2 | Input rejected before dispatch | `/address_id` |
| Invalid nested `items[0].quantity` in a future schema | Input rejected before dispatch | `/items/0/quantity` |

These are **input** pointers, so do not prefix them with `/properties`, `/arguments` or `/structuredContent`. Missing required and unexpected properties use the property's own path. Array indexes start at zero. A property containing `/` escapes it as `~1`; `~` becomes `~0`. An error applying to the whole input uses an empty path, not `/`. Use one intentional error per case to make the expectation clear.

By contrast, **Successful tool result** and **MCP tool error** assertions address the **returned MCP result**, for example `/structuredContent/count` or `/structuredContent/code`. An owned-address lookup that returns `isError: true` is a tool-error case, not an invalid-input case. Transport failures do not count as successful expected tool errors.

Diego's four successful catalog snapshots and two invalid-input cases are correct for the baseline seed. The snapshots include inventory, so later order writes can legitimately make them fail. Before the order workshop, edit those cases in Forge to assert stable fields (count, currency, SKU and price) rather than all stock values. Preserve case IDs and schema hashes through the UI.

## Standalone Node MCP check

After installing root and native dependencies and starting/seeding PostgreSQL, run `npm run test:mcp`. This uses the official MCP client against the committed native manifest through MCPack over stdio. It checks discovery, four category queries, invalid enum/extra-property rejection as MCPack protocol errors (`-32602`, `INVALID_ARGUMENTS`), and another valid call after rejection.

This is a separate protocol test, not a headless runner for `forge.cases.json`. It does not prove the Forge HTTP transport, UI case runner, agent reasoning, or future JWT behavior. Inspector testing supplies the current Forge HTTP evidence; the CLI agent comes later.
