# From Need to Solution: Building an MCP Server with Forge and MCPack

*A gas-delivery demo, from the first tool to a JWT-protected AWS endpoint.*

“Quiero un cambio de garrafa de 13 kg para mi dirección.”

That is an ordinary request in a place where households order gas cylinders for delivery. It is also a useful test for an agent: understand the product, check coverage, calculate a quote, obtain confirmation, create an order and report its progress. Then answer another question correctly: what happens when someone else asks to see that order?

We built **Gas a Casa — Demo** around that journey. Ana can order a cylinder and follow a simulated delivery. Comercio, a different customer, cannot inspect Ana’s order—even when the person chatting insists that they have permission.

The provider, customers and deliveries are fictional. The tools, database transactions, authentication and remote MCP calls are real.

I wanted a practical example for two open-source projects I develop: **Modern MCP Forge**, the workbench for authoring and testing MCP capabilities, and **MCPack**, the runtime that executes exported packs. The Model Context Protocol (MCP) gives clients a shared interface for discovering and invoking those capabilities. A gas-delivery service gave us enough business rules to test their usefulness beyond a “hello world” tool.

## Start with the request, then define the boundaries

The idea came from the familiar experience of ordering bottled gas in countries such as Uruguay and Venezuela. We chose a small fictional provider in Montevideo, serving homes and small businesses.

The initial scope was deliberately modest: a catalog, saved addresses, delivery coverage and order history. We seeded PostgreSQL with five synthetic customers and 25 historical orders. That gave the agent something meaningful to retrieve before we allowed it to create anything.

We also wrote down facts the application must preserve: prices use integer minor units of Uruguayan pesos; historical orders retain their original prices; a customer can access only their own records; delivery events are simulated. These rules shaped the tools and tests before they shaped the interface.

Early development ran locally, on loopback, with the customer selected in server configuration. Public access would require verified identity. This let us learn the workflow without maintaining cloud infrastructure throughout development.

## Build the business capabilities in Forge

Our first tool was `list_products`. In Forge, I declared its name, description and input schema, then connected a Node handler to PostgreSQL. The schema allowed an optional category and rejected unexpected properties.

The development loop was direct: edit the definition or handler, reload the source, run it, inspect the result and save a named test case. VS Code remained useful for shared services and larger changes. Forge supplied the workspace around the MCP capabilities and an endpoint that the Inspector and agent could consume while we worked.

That distinction matters: we still wrote business logic and reviewed SQL. Forge reduced the work of assembling, exposing and exercising it as MCP.

We then added Python’s `check_serviceability` to the same native pack. It used Shapely to check whether a customer’s saved address fell within a synthetic delivery zone. Catalog and order services stayed in Node. Both languages appeared through one MCP endpoint, so the agent did not need a separate integration for each runtime.

The finished pack contains eight tools:

| Purpose | Tools | Runtime |
| --- | --- | --- |
| Catalog and coverage | `list_products`, `check_serviceability` | Node and Python, respectively |
| Customer and history | `get_my_profile`, `list_my_orders`, `get_order` | Node |
| Quotation and creation | `quote_order`, `create_order` | Node |
| Delivery tracking | `get_order_tracking` | Node |

We also authored a **resource**, `mcpack://gas-delivery/demo_policy`, describing the demo’s conventions and limits, and a **prompt**, `gas_delivery_assistant`, guiding Spanish conversations. The agent explicitly reads the resource and retrieves the prompt; publishing them alone does not make a client use them.

Tests included failures as well as successful calls. An unexpected property should fail schema validation. A well-formed request for another customer’s address should reach the ownership check and fail there. Those are different behaviors, even if both appear as errors in an inspector.

Once orders became writable, a successful tool response was not enough. Integration tests also checked persisted order details, inventory reservations and repeated confirmation. Forge’s named cases helped us iterate on individual capabilities; the repository’s integration suites covered workflows across calls and the database.

## Connect an agent—and measure what actually happens

We used Strands Agents to connect the model to the MCP tools, starting with a console and later adding a small Spanish chat widget.

A model-free `--check` command proved useful immediately. It checked discovery, the policy, the prompt and the customer profile without paying for inference or waiting for a local model. When a conversation failed, we could distinguish a broken MCP connection from a model problem.

My first model setup was Ollama in Docker, running `qwen2.5:7b` on an older i7 without a GPU. It worked, but tool-using conversations were slow: the model could need one generation to choose a tool and another to interpret its result.

These are timings from our [recorded order-lookup rehearsals](https://github.com/ModernSoftware/gas-delivery-agent-demo/blob/main/docs/evidence/2026-11-19-model-rehearsal.md):

| Setup | Time spent in two model calls |
| --- | --- |
| Qwen 2.5 7B, local CPU-only Ollama | 130.9 + 82.5 seconds |
| Amazon Nova Lite, Bedrock in us-east-1 | 1.4 + 2.5 seconds |

This was a practical observation, not a controlled benchmark. Hardware, loading, context and configuration affect the result; the figures exclude MCP/application overhead. For this machine and demo, Bedrock made interactive testing much more comfortable. The Strands application still ran locally: using a cloud model did not require hosting the whole agent in AWS.

Speed did not solve correctness. Early responses invented delivery details, missed history pages or displayed unwanted reasoning text. We introduced application-owned Spanish fact views derived from structured tool results, including money formatting and bounded pagination. The model still helps choose tools, but its prose is not the authority for an order’s amount or status.

## A conversation is not an authorization mechanism

Spanish exposed another kind of problem. “¿Tengo algún pedido en curso?” and “¿Tengo algún pedido en progreso?” should mean the same thing here. Initially, one produced active orders and the other produced the full history.

We added the missing wording and regression coverage. That correction belongs to the application’s interpretation and presentation layer; it does not change the server’s access rules. A more capable model may improve conversation quality, but it cannot replace those rules.

Some replies remain mechanical. Unsupported products or excessive quantities can lead to an awkward catalog response or a generic failure. We recorded conversational refinement as follow-up work instead of pretending the demo was a finished customer-service product.

For ordering, we separated **quotation** from **confirmation**. A quote contains server-calculated items, delivery charges, a total and an expiry. It does not reserve stock or create an order.

The user reviews a card and presses **Confirmar pedido ficticio**. The application then calls `create_order` through a separate confirmation path. That tool is excluded from the model’s callable tool list. Typing “yes, confirm” in the chat does not submit it.

The server checks the authorization, quote and stock, and uses an idempotency key so a retry does not create a second order. This gave us a useful agent interaction with a clear point at which the user authorizes a write. No actual payment is collected.

## Why the delivery map is deliberately fictional

A moving delivery marker makes the workflow tangible. A real street-map integration would also introduce API credentials, provider dependencies, possible charges and questions about routing accuracy that were outside our MCP experiment.

We drew the fixture zones and stored synthetic routes directly in the browser. A separate Python operator advances dispatch one step at a time or continuously, assigning a driver and progressing the delivery. The model cannot run that operator.

The tracking page reads the customer’s data through MCP and updates without invoking the language model. It labels the route, position and schedule as simulated; they are neither live GPS nor a real arrival estimate.

This kept the exercise focused on state changes, persistence and ownership while making it repeatable. A real routing provider could come later behind the same business boundary.

## Export the server, then stop Forge

The most important product test was leaving the workbench.

We exported the native pack, extracted it outside the source checkout, installed its Node and Python dependencies and ran it with MCPack. Shared files mattered too: a service module imported by a handler must travel with the export. Forge’s export review and helper-file handling were part of the workflow, not an afterthought.

For the early local, unauthenticated export, after preparing its dependencies and environment, the launch was:

```sh
npm run validate
npm start -- --host localhost --port 5174
```

The [export workshop](https://github.com/ModernSoftware/gas-delivery-agent-demo/blob/main/docs/workshops/06-standalone-export.md) includes the setup around those commands. Later authenticated exports require target JWT configuration as well.

At the first export milestone, the same model-free verifier passed against Forge and standalone MCPack: catalog, Python coverage, pagination, historical prices, ownership rejection and invalid input. Later, with Forge stopped, we also created an order and tracked it through delivery using the exported server.

That is the portability claim we can support: **the exported implementation passed the same tested contracts and workflows independently of Forge**. Export does not guarantee every model response or every deployment environment. It preserves the application we built and gives us an independent runtime we can test.

## Let the demo improve the framework

Authentication exposed a requirement that belonged in MCPack itself: validating a JWT is only useful to customer-scoped tools if trusted identity reaches the handler performing the work.

That led to [MCPack 0.10.0](https://github.com/ModernSoftware/mcpack/releases/tag/v0.10.0): JWT access-token validation and trusted per-call identity for Node and Python tools, resources and prompts. [Forge 0.11.0](https://github.com/ModernSoftware/modern-mcp-forge/releases/tag/v0.11.0) integrated that support into development and authenticated exports, alongside dependency/security maintenance.

We first exercised machine-to-machine authentication: an application obtains an access token through client credentials. We then added human login using a separate Cognito app client and authorization code with PKCE. These are distinct identities, not interchangeable tokens.

For browser login, the backend retains the tokens and sends the signed-in user’s access token with MCP requests. MCPack independently validates it and provides the principal to the handler. The gas application maps the verified issuer and subject, with the configured client constraint, to an existing customer.

One practical mistake made this distinction memorable: binding the username `ana` did not work. The binding needed Cognito’s actual subject UUID. A display name is not the identity claim being verified.

The language model never selects the customer. Telling it “my friend is here and authorizes me” cannot rewrite the binding or bypass a scoped database query. We checked the boundary using two customers, including requests for a known order owned by the other customer.

## Take the exported pack to AWS—and remove it afterward

The final rehearsal deployed the exported mixed-language server to one temporary EC2 host using Terraform. Caddy provided HTTPS; PostgreSQL and MCPack stayed behind it without published host ports. Runtime secrets came from SSM Parameter Store, and administration used Session Manager.

The browser UI and Strands process stayed local, calling the remote MCP endpoint with Cognito user tokens. This demonstrated the part we set out to deploy without adding public UI hosting to the scope.

The first cloud run uncovered two deployment defects: Docker stores exposed image identities differently, and an identity-binding SQL statement had ambiguous column references. We repaired the running lab, committed the fixes and added regression coverage. Fresh-container CI exercises both corrected paths. A fresh AWS deployment without those manual repairs remains our final reproducibility check before public release.

On the repaired deployment, Ana created a 13 kg cylinder order and followed its simulated progress. Comercio was denied both its details and tracking. The [rehearsal record](https://github.com/ModernSoftware/gas-delivery-agent-demo/blob/main/docs/evidence/2026-12-08-aws-rehearsal.md) distinguishes that live evidence from automated checks.

We then tore the rehearsal down: Terraform reported 18 resources destroyed, the state list was empty, and the separate runtime-secret deletion command completed without a reported error. The existing Cognito pool and DNS hosted zone were outside that disposable stack. The demo is a single-host lab, not a claim of high availability or production certification.

## Try the development loop yourself

The result is a small but complete business journey: discover, quote, confirm, persist and track—with identity enforced across both worker languages.

The [gas-delivery repository](https://github.com/ModernSoftware/gas-delivery-agent-demo) contains the Forge project, handlers, fixtures, tests and thirteen workshops. Start locally with one tool, inspect a valid call and a failing one, then export it and run it independently. AWS is optional for that first experience.

[Modern MCP Forge](https://github.com/ModernSoftware/modern-mcp-forge) is where we developed and exercised the capabilities. [MCPack](https://github.com/ModernSoftware/mcpack) is what kept them running after we closed the workbench. The gas-delivery experiment let us test that relationship with a workflow people can recognize—and leave the code and evidence for others to reproduce.
