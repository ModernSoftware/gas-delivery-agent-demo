# Architecture and boundaries

## Implemented now

Node standard-library scripts manage PostgreSQL 17 through Docker Compose on loopback. The database stores five synthetic customers, five base addresses (eight after the optional coverage fixtures), two rectangular demonstration zones, five products, current available stock and 25 orders with items/events. One Forge-authored native source exposes five tools, a JSON policy resource and a Spanish prompt through MCP.

The fixture generator creates stable historical records from one fixed clock. Database constraints catch malformed money, quantities, foreign keys and address/customer mismatches. Customer services scope reads to an explicit local actor and preserve historical prices/address snapshots. Trusted JWT identity and transactional order creation remain later work; the local selector and database constraints do not secure a public service.

## Local agent flow

```mermaid
flowchart TD
  U["Spanish CLI chat"] --> A["Local Strands agent"]
  A --> M["Chosen model provider"]
  A --> F["Forge MCP endpoint"]
  F --> N["Node catalog and history"]
  F --> P["Python coverage"]
  F --> G["Node policy and prompt"]
  N --> D["Local PostgreSQL"]
  P --> D
```

Forge remains a trusted local authoring/testing workbench. Its Node/Python native workers run application code. Node provides catalog/customer history and guidance; Python checks coverage. Commercial transactions, dispatch and ETA simulation are later additions. All helpers stay within one native source so it can be exported.

The CLI explicitly reads `mcpack://gas-delivery/demo_policy` and retrieves `gas_delivery_assistant(question)`; registering tools alone does not provide that content. It exposes an exact read-only tool allowlist to Strands, bounds execution and keeps each conversation in its own process memory. The CLI has a model-free connection check. Live inference requires explicit provider/model selection; hosted inference can cost money without hosting the agent in AWS. The minimal Spanish website follows the CLI rehearsal.

Automated agent tests run the same native source through standalone MCPack over loopback HTTP with a scripted model driving the real Strands loop. This establishes protocol/context/tool behavior, not live-model quality or portability of an actual Forge export.

The initial customer is selected by `DEMO_CUSTOMER_ID` in development configuration and loaded when workers start. Switching profiles requires reload; never implement a mutable global 'current user' that changes between overlapping calls. Public tool arguments do not establish identity.

Later, the standalone MCPack host validates JWTs and carries a trusted per-invocation principal to handlers; the application maps it to a customer. Forge 0.10.0 and MCPack 0.9.1 do not provide that complete identity path today. See [the identity decision](decisions/001-local-identity.md).

## Future deployment

Export the actual native source, install its locked dependencies, prove it runs with Forge stopped, then containerize that artifact. Terraform will provision an authenticated HTTPS MCP service and durable data for a bounded AWS rehearsal. A locally running Strands agent may call Bedrock inference and the AWS MCP endpoint; hosting the agent itself in AWS is a separate choice.

No cloud infrastructure, JWT verifier, delivery simulator or website is implemented yet. There is no deployment toggle that can make the synthetic identity safe for public use.
