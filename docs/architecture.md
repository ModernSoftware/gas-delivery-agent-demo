# Architecture and boundaries

## Implemented now

Node standard-library scripts → Docker Compose → PostgreSQL 17 on loopback. The database stores five synthetic customers, five addresses, two rectangular demonstration zones, five products, current available stock and 25 orders with items/events. It does not yet expose an API or MCP endpoint.

The fixture generator creates stable historical records from one fixed clock. Database constraints catch malformed money, quantities, foreign keys and address/customer mismatches. Application authorization and transactional order creation are later work; these constraints alone do not secure a public service.

## Intended local flow

```mermaid
flowchart TD
  U["Spanish chat UI"] --> A["Local Strands agent"]
  A --> M["Chosen model provider"]
  A --> F["Forge MCP endpoint"]
  F --> N["MCPack Node worker"]
  F --> P["MCPack Python worker"]
  N --> D["Local PostgreSQL"]
  P --> D
```

Forge remains a trusted local authoring/testing workbench. Its Node/Python native workers run application code. Node handles commercial transactions and integration; Python handles coverage, dispatch and ETA calculations. All helpers stay within one native source so it can be exported.

The initial customer is selected by `DEMO_CUSTOMER_ID` in development configuration and loaded when workers start. Switching profiles requires reload; never implement a mutable global 'current user' that changes between overlapping calls. Public tool arguments do not establish identity.

Later, the standalone MCPack host validates JWTs and carries a trusted per-invocation principal to handlers; the application maps it to a customer. Forge 0.10.0 and MCPack 0.9.1 do not provide that complete identity path today. See [the identity decision](decisions/001-local-identity.md).

## Future deployment

Export the actual native source, install its locked dependencies, prove it runs with Forge stopped, then containerize that artifact. Terraform will provision an authenticated HTTPS MCP service and durable data for a bounded AWS rehearsal. A locally running Strands agent may call Bedrock inference and the AWS MCP endpoint; hosting the agent itself in AWS is a separate choice.

No cloud infrastructure, JWT verifier, agent, simulator or web server is implemented in this foundation. There is no deployment toggle that can make its synthetic identity safe for public use.
