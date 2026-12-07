# ADR 001: Fixed synthetic identity first; trusted MCPack identity before deployment

Status: accepted for initial authoring, 17 November 2026. Extended by [ADR 002](002-jwt-machine-identity.md) on 6 December 2026: the required framework identity channel and local application mapping are now implemented. Public customer login/deployment remain gated.

## Decision

Start entirely locally. `APP_ENV=local` and `DEMO_CUSTOMER_ID=customer-a` select Ana Demo. Keep application services designed to receive an actor separately from their business arguments. The model is not asked for a customer number to establish ownership.

The initial catalog tool needs no customer-specific data. The Python address-coverage tool resolves the fixture customer from explicit worker configuration and scopes its database query. Workshop 3 extends this pattern to profile/history, passing an actor separately into the supplied service. The current `db:inspect` command already demonstrates the configured customer's history, but is not an MCP tool.

For Forge, set variables in the process that launches the workbench and explicitly forward the required names in each worker's `inheritEnv`. MCPack does not load `.env` automatically. A fixture configuration is a developer convenience, not login or multi-user authentication.

## Product evolution committed to the roadmap

[Issue #8](https://github.com/ModernSoftware/gas-delivery-agent-demo/issues/8) requires an explicit trusted per-call principal contract in MCPack. Design it generically, not as a Cognito-only field. Carry only bounded necessary identity/claims from the trusted authenticated host through runtime/IPC into Node and Python contexts. The model cannot populate this channel through arguments. Do not pass raw tokens into handlers or logs.

Cover tools, resources, prompts, concurrent and queued calls, cancellation and process restart. Prove A/B isolation and direct-client authorization. Preserve existing local behavior where appropriate and publish a tested MCPack release before upgrading both Forge and its export template.

Authentication supplies a verified `(issuer, subject)`; application data maps that pair to an internal customer. A display customer number is neither the JWT subject nor a password. Memberships for shared business accounts are deferred.

## Deployment gate

The public application must reject missing identity and have no fixture-customer fallback. Every owned read/write still enforces customer ownership, approval status and policy. Before AWS exposure, test forged arguments, another customer's order/tracking number, wrong issuer/audience/scope, expired tokens and concurrent sessions. JWT endpoint admission alone is insufficient.

No Cognito pool is required for local tool authoring. Provider integration and its budget are considered after the local flow and generic identity channel are ready.
