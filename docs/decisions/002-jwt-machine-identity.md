# ADR 002: Verified machine identity mapped to a demo customer

Status: implemented for Workshop 11, 6 December 2026. Extends ADR 001; public customer login and AWS deployment are still pending.

## Decision

Use published MCPack 0.10.0 and Forge 0.11.0. The HTTP host verifies access tokens with configured issuer, signing keys, client and scope. MCPack supplies an immutable trusted principal in each Node/Python call context. Handlers do not parse bearer tokens or trust tool arguments, chat text, headers carrying customer IDs, or `_meta.principal`.

JWT mode looks up `(issuer, subject)` in `gas_demo.customer_identities`, requires an enabled binding and matches `client_id` when one is pinned. An operator provisions bindings; no public tool can create or modify them. The principal and customer are resolved afresh for each call, without a mutable shared current customer. An in-flight operation may complete if the binding changes after its lookup; new operations resolve it again.

`GAS_IDENTITY_MODE=local` preserves existing anonymous authoring. JWT mode never falls back to `DEMO_CUSTOMER_ID`. A trusted principal arriving in local mode is rejected to catch a forgotten mode setting. Missing or malformed identity and unknown/disabled/mismatched bindings fail closed. Domain services continue to apply ownership, approval, stored prices, quote validity and idempotency.

The application acquires OAuth client-credentials tokens, caches them briefly, renews them before expiry and attaches them only to the configured MCP endpoint. Credentials stay outside model context, tool arguments, browser payloads and exported packs. A 401 invalidates the token cache without automatically replaying a potentially mutating request. Checkout retains its separate explicit user confirmation and application signature.

## Deliberate scope

This proves M2M authentication with one machine mapped to one synthetic customer. Separate machine clients represent Ana and Comercio in the lab. This is not a multi-user browser login design. All sessions in one web process share that process's configured machine identity, though conversations and confirmation state remain isolated.

Public customer access requires a separate human login/delegation design, per-session authenticated MCP credentials, HTTPS deployment and corresponding isolation tests. An application-wide M2M credential must not be treated as the identity of every visitor. Existing loopback/APP_ENV guards remain enabled.

Public policy resources and prompts require authenticated identity in JWT mode but do not require a customer mapping because they contain no customer data. Every customer tool, including catalog access in this lab, requires the binding. No operator provisioning or simulation capability is exposed to the model.

## Evidence

`npm run test:identity` exercises real signed JWTs, the published HTTP validator, both actual worker languages, concurrent principals, missing/forged credentials, spoofed metadata, binding denial, mismatched modes, confirmation ownership, persistence, token renewal and the Strands/web application without paid inference. Workshop 11 adds the human Forge/Cognito/export acceptance run. Authentication unit/integration tests do not establish live-model conversational quality or public deployment readiness.
