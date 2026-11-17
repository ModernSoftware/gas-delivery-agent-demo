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

The catalog workshop lists deterministic named cases for Diego to save in Forge. Forge invalid-input cases can fail before reaching a worker; they do not prove standalone network validation. The workshop has not been completed merely because foundation CI is green.

## Later verification

- MCP discovery/calls, resource reads and prompt retrieval through Forge and standalone export.
- Independent database assertions for writes, stock races and uncertain outcomes.
- Node/Python identity isolation and direct-client bypass tests.
- Agent evaluations for Spanish tool use and evidence-grounded responses.
- Export portability with Forge stopped; AWS TLS/JWT/restart/load/cost and teardown evidence.

Never treat a tool's success string or an LLM's self-reported pass as the only persistence oracle.
