# Standalone export rehearsal: 20 November 2026

Source: Diego's supplied Windows/Git Bash terminal transcript and the two attached JSON reports. This records a user-run rehearsal; no hosted inference was performed by the automated review.

The original Forge export worked after selecting the service helper in **Additional files**. Diego also tested `fix/native-export-local-imports`, which includes that ESM helper automatically, and reported both paths working. The original exporter did support the file; PR #42 improves dependency discovery and the review experience.

## Artifact and installation

User-reported SHA-256 of `gas-delivery-native.tar.gz`:

```text
c4d75697ca66ab6fd0579bb7e6d7464a4f5170bb5b02cab56b34570a2e57f70c
```

The archive itself was not attached, so review did not independently recompute this hash. The transcript does not identify which Forge commit produced this particular archive; do not attribute the hash to a commit retrospectively.

- Extracted outside the checkout at `C:/gas`.
- Clean host and pack `npm ci` completed; both npm audits reported zero vulnerabilities for those dependency sets at that time. This does not cover Forge's dependencies or the Python packages.
- A fresh Python 3.12.16 environment installed the exported requirements (psycopg 3.3.9 and Shapely 2.2.0).
- `mcpack validate pack/mcpack.json` passed. Validation alone does not execute worker imports.
- The standalone host listened on `http://[::1]:5174/mcp` after `--host localhost --port 5174`. The client successfully used `http://localhost:5174/mcp`.
- An initial `ECONNREFUSED 127.0.0.1:54329` showed PostgreSQL was unavailable at that moment. A later run passed actual database-backed calls; this was not evidence of another missing export file. The transcript does not identify the exact recovery action.

The supplied sequence establishes independent MCPack execution with exported dependencies. It does not explicitly log Forge shutdown/restart order; the baseline against Forge was captured after the standalone checks. The reproducibility instructions continue to recommend stopping Forge during the standalone run.

## Verification and live answers

`forge-baseline(1).json` and `export-standalone(1).json` are semantically identical:

- `passed: true`, `synthetic: true`, `modelInvoked: false`.
- Five tools, `mcpack://gas-delivery/demo_policy`, `gas_delivery_assistant`, seven owned orders.
- Catalog, Python coverage, owned pagination, saved historical prices, active order, foreign address/order rejection and invalid-input rejection all passed.

Nova Lite (`amazon.nova-lite-v1:0`, `us-east-1`) then completed both supplied questions against the independent endpoint. Coverage showed UYU 150.00 and the read-only restriction. History displayed seven orders, saved amounts, Spanish statuses and Montevideo timestamps without displayed reasoning or unsupported delivery promises.

The second `list_my_orders` call was labeled `history`: bounded application continuation fetched the remaining page after the model finished. It is an actual MCP call, not invented history or a duplicate order operation.

Local export functionality is accepted for this milestone. This is not AWS deployment, JWT authorization, write-workflow validation or a certification of every possible model answer.

## Follow-up

The next demo slice is [Workshop 7: Spanish web chat](../workshops/07-spanish-web.md), followed by Forge-authored quote/confirmation/order tools. The Forge dependency audit is tracked in [Forge #43](https://github.com/ModernSoftware/modern-mcp-forge/issues/43) for separate maintenance before a new Forge release. Trusted MCPack identity propagation remains required by [#8](https://github.com/ModernSoftware/gas-delivery-agent-demo/issues/8) before public deployment.
