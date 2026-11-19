# Synthetic data reference

All amounts are integer hundredths of UYU. Product capacities/materials/prices are illustrative, not verified local commercial offerings. “Cambio” represents exchange for a filled compatible cylinder, not onsite gas transfer instructions. Coordinates are generic synthetic points, not identified homes; rectangles are not official delivery coverage.

## Customers

| ID | Number | Name | Current state | History |
| --- | --- | --- | --- | ---: |
| `customer-a` | `CLI-DEMO-0001` | Ana Demo | approved | 7 orders |
| `customer-b` | `CLI-DEMO-0002` | Comercio Demo | approved | 7 orders |
| `customer-c` | `CLI-DEMO-0003` | Luis Demo | pending_review | 0 orders |
| `customer-d` | `CLI-DEMO-0004` | María Demo | approved | 6 orders |
| `customer-e` | `CLI-DEMO-0005` | Pablo Demo | disabled | 5 historical orders from before disablement |

Fixture email addresses use `example.invalid` and must never receive real messages. There are no passwords, JWTs, telephone numbers, real IDs or Cognito subjects in the fixture.

## Catalog

| SKU | Description | Price minor | Stock at scenario start |
| --- | --- | ---: | ---: |
| `EX-ACERO-13` | Cambio de garrafa de acero de 13 kg | 95000 | 12 |
| `NV-ACERO-13` | Garrafa nueva de acero de 13 kg, llena | 220000 | 6 |
| `EX-COMPUESTO-10` | Cambio de garrafa de material compuesto de 10 kg | 80000 | 8 |
| `EX-ACERO-45` | Cambio de cilindro de acero de 45 kg | 320000 | 4 |
| `COCINA-PORTATIL` | Cocina portátil de demostración | 140000 | 5 |

Available stock is the starting snapshot after seeded historical/active orders; seeding does not decrement it again. Later order creation needs real transactional reservation. Delivery fees: zone A 15000; zone B 20000. Ana's current example: 95000 + 15000 = 110000 (UYU 1100).

## History and time

25 orders: **18 delivered, 5 cancelled, 1 assigned, 1 out for delivery**. Each has one item and a chronological status-event path. Delivered cash orders are `collected_simulated`; cancelled ones are `void`; active ones are `due`. No online payment or refund engine is implied.

The anchor is `2026-11-17T12:00:00.000Z` (Montevideo 09:00). The oldest order was created on 23 October. Orders before number 20 store unit prices 1000 minor units lower than today's catalog, deliberately demonstrating immutable historical prices. Reordering must use a fresh current quote.

| Known question | Data to retrieve |
| --- | --- |
| “¿Cuál es mi pedido pendiente?” as Ana | `ORD-DEMO-0025`, `out_for_delivery`, total 110000 |
| “¿Qué pedí en mi última entrega?” as Ana | Most recent `delivered` order by `created_at`, not the active order |
| “¿Tengo pedidos cancelados?” as Ana | `ORD-DEMO-0013` |
| Another customer's known tracking number | Owned query returns no record; tracking is not authorization |
| “Quiero repetir mi último pedido” | Read prior items, then current catalog/stock and a new confirmation |

The active statuses are seeded snapshots. Driver assignment tables, routes and moving GPS are future work. The pending customer intentionally has no prior approved purchases.

`db:seed` is transactional, version/fingerprint checked and does not overwrite existing work. A changed fixture or generator that changes the dataset requires a deliberate local reset. `db:verify` checks the baseline facts; it may appropriately fail after manually changing a known fixture order's status. Do not interpret it as a general live-application health endpoint.

## Optional coverage addresses

`npm run db:coverage-fixtures` adds `address-a-zone-b`, `address-a-boundary` and `address-a-outside`, all owned by `customer-a`. The original fixture remains five addresses; with this workshop extension the database has eight. Customers and order history are unchanged. The command uses `db/workshops/02-serviceability.sql`, is idempotent, and refuses conflicting ownership/coordinates. The boundary point is covered; the outside point has no stored zone. Reset removes the optional addresses; run the fixture command again afterwards.
