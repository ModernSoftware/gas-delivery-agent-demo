# Workshop 9 interim rehearsal — 25 November 2026

Diego supplied Windows/Git Bash command output and a screenshot while continuing the live scenarios. The reviewed branch head was `ab52d0e9e961713b844bec6e44d738daa186867d`, which merges main into the previous Workshop 9 head without changing its file tree. PR #15 is merged and PR #16 targets main.

## Observed results

- Dependency installation, database startup, migration/seed preservation and coverage fixtures completed. `db:verify` reports the original 5 customers, 25 orders and 25 items before the interactive session.
- Syntax/fixture checks and all 7 Node tests passed.
- Workshop 8 integration checks passed (6 scenarios plus parent), including transactional persistence, rollback, expiry, idempotency and stock contention.
- The 39 authored Forge cases replayed through the pack. Web checkout API checks passed (7 scenarios; the dedicated browser case is intentionally skipped in that command).
- The separate checkout Chrome scenario passed.
- Live Nova Lite in us-east-1 successfully called profile, catalog and quote tools. Subsequent questions used owned-order history, including application pagination continuation.
- The screenshot shows a receipt for ORD-DEMO-0026 and an eight-order own history. That is consistent with one new order added to Ana's seven seeded orders. It does not establish the other, still-in-progress manual scenarios or a fresh standalone export.

## Layout defect and correction

The completed card remained outside the conversation's scroll area. Its minimum height and the surrounding fixed content squeezed history and pushed the input off-screen, creating nested scrolling. Earlier browser checks verified creation and receipt rendering but did not exercise another history question after confirmation.

The correction places checkout in the conversation timeline, associates the review with its quote turn for session reload, and collapses completed receipt details. Later responses follow the receipt; the conversation has one scrolling region and the input remains outside it. A small review button returns to a pending quote or unresolved request without confirming it. The existing application approval, durable journal and idempotency behavior remain intact.

Browser regression coverage now exercises a lost confirmation response, explicit recovery, compact receipt, eight-order history after checkout in the iframe, detail expansion/collapse, mobile follow-up history, reload with preserved ordering, and a subsequent pending quote/discard. Assertions cover visible replies/input and absence of page-level vertical overflow, not merely the presence of receipt text in the DOM.

## Dependency warning

The supplied root install reported one moderate vulnerability; native-source installation reported zero. Root `npm audit` identified transitive `@hono/node-server` 1.19.19, advisory GHSA-rmxm-3fg6-px4f. A targeted update resolves it to 2.1.11 within the MCP SDK's declared supported dependency range. Only that dependency's lockfile entry changed, with no forced upgrade or direct dependency changes. After a clean install, the root audit reports zero vulnerabilities. This is separate from the broader Forge audit backlog.

Continue the remaining Workshop 9 live scenarios and optional static confirmation validation cases. This interim review does not mark the whole workshop complete or start the dispatch milestone.
