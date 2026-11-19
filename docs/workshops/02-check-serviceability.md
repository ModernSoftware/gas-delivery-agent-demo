# Workshop 2: Add Python `check_serviceability` in Forge

Goal: add a useful Python capability alongside the existing Node catalog in the **same** native source. Diego creates the worker/tool declaration and saves the cases through Forge. The code below is supplied for wiring; this PR does not pre-create the Python module or change the working manifest.

The tool takes an owned saved address ID, calculates coverage from PostgreSQL zone geometry, and returns a delivery fee in UYU minor units. It is read-only: it does not assign zones, approve customers or create an order. The local customer comes from `DEMO_CUSTOMER_ID`, never an argument selected by the model. This is a development selector, not authentication. JWT-derived identity remains a later MCPack milestone.

## 1. Prepare the database and Python dependencies

From the **repository root**, with the existing database running:

```sh
npm run db:migrate
npm run db:seed
npm run db:coverage-fixtures
npm run db:verify
```

The optional fixture command adds three synthetic addresses for Ana without editing the original five addresses or 25 orders. Re-running preserves existing data; conflicting coordinates/owners cause a rollback and error. A deliberate database reset removes these optional rows, so run the command again afterwards. No reset is needed to start this workshop.

Using Python 3.11+ and `uv`, from the repository root:

```sh
cd gas-mcp-server/native/gas-delivery
uv venv --python 3.12 .venv
```

If `.venv` already exists, reuse it. In VS Code, create `requirements.txt` **inside this native source**:

```text
psycopg[binary]==3.3.9
shapely==2.2.0
```

Install into that environment. Git Bash/MINGW64 on Windows:

```sh
uv pip install --python .venv/Scripts/python.exe -r requirements.txt
```

PowerShell uses the same command, or `uv pip install --python .\.venv\Scripts\python.exe -r requirements.txt`. On macOS/Linux:

```sh
uv pip install --python .venv/bin/python -r requirements.txt
```

Commit `requirements.txt`; do not commit `.venv`. These are pinned direct dependencies; a cross-platform dependency lock/export rehearsal is later work. Shapely provides polygon containment including boundaries and holes. Psycopg supplies parameterized PostgreSQL reads. Nothing is installed in Forge's own environment.

## 2. Declare the tool and a new Python worker

Open the existing project at `gas-mcp-server/`. Choose **Add tool**, select the existing native source `gas-delivery`, then **Create a new worker and handler**. Choose **Python**, worker ID `coverage`, module `./coverage.py`, tool/handler name `check_serviceability`. Preserve the existing `main` Node worker and `list_products` binding.

Spanish description:

> Comprueba si una dirección guardada del cliente actual está dentro de una zona de entrega de demostración. Devuelve cobertura y costo de envío en centésimos de UYU. No crea pedidos ni modifica la dirección.

On **Definition → Edit as JSON**, use this input schema:

```json
{
  "type": "object",
  "properties": {
    "address_id": {
      "type": "string",
      "minLength": 1,
      "maxLength": 100,
      "description": "ID de una dirección guardada del cliente actual."
    }
  },
  "required": ["address_id"],
  "additionalProperties": false
}
```

In the generated worker's manifest settings, set `executable` to `./.venv/Scripts/python.exe` on Windows or `./.venv/bin/python` on macOS/Linux. These paths are relative to `gas-mcp-server/native/gas-delivery/mcpack.json`, **not** the repository root. Preserve the generated binding and merge:

```json
"inheritEnv": ["APP_ENV", "DATABASE_URL", "DEMO_CUSTOMER_ID"]
```

Use the environment from [Workshop 1](01-list-products.md#3-pass-the-environment-into-forge-and-its-worker), with `DEMO_CUSTOMER_ID=customer-a`. Changing a terminal variable after Forge starts does not update its workers; restart Forge when switching customers. A missing interpreter/dependency may temporarily fail source startup until these settings and code are saved.

## 3. Wire the generated Python module

Replace only the new Python placeholder in `coverage.py` with this code. Keep the Node module intact. If Forge generated a different Python handler key, match its binding when returning the `tools` dictionary.

```python
import json
import os
from urllib.parse import urlsplit

import psycopg
from psycopg.rows import dict_row
from shapely.geometry import Point, shape


def create_worker(context):
    if os.environ.get('APP_ENV') != 'local':
        raise RuntimeError('Este ejemplo requiere APP_ENV=local.')

    customer_id = os.environ.get('DEMO_CUSTOMER_ID')

    if customer_id not in {f'customer-{letter}' for letter in 'abcde'}:
        raise RuntimeError('Configura un cliente ficticio válido.')

    database_url = os.environ.get('DATABASE_URL', '')
    url = urlsplit(database_url)

    if (url.scheme != 'postgresql' or url.hostname != '127.0.0.1'
            or url.path != '/gas_delivery_demo' or url.query or url.fragment):
        raise RuntimeError('Configura la base local de demostración.')

    def result(payload, is_error=False):
        return {
            'content': [{'type': 'text', 'text': json.dumps(payload, ensure_ascii=False)}],
            'structuredContent': payload,
            'isError': is_error
        }

    def check_serviceability(args, call):
        call.signal.throw_if_aborted()

        with psycopg.connect(
            database_url,
            connect_timeout=3,
            options='-c statement_timeout=5000',
            row_factory=dict_row
        ) as connection:
            connection.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
            address = connection.execute(
                '''SELECT id, latitude, longitude
                   FROM gas_demo.addresses
                   WHERE id = %s AND customer_id = %s''',
                (args['address_id'], customer_id)
            ).fetchone()

            if address is None:
                return result({
                    'code': 'ADDRESS_NOT_FOUND',
                    'message': 'No se encontró esa dirección entre tus direcciones guardadas.'
                }, is_error=True)

            zones = connection.execute(
                '''SELECT id, name, delivery_fee_minor, geometry
                   FROM gas_demo.delivery_zones ORDER BY id'''
            ).fetchall()

        call.signal.throw_if_aborted()

        # GeoJSON uses longitude, latitude. Stored zone_id is not the coverage oracle.
        point = Point(float(address['longitude']), float(address['latitude']))
        matches = []

        for zone in zones:
            polygon = shape(zone['geometry'])

            if polygon.geom_type != 'Polygon' or not polygon.is_valid or polygon.is_empty:
                raise RuntimeError('La geometría configurada para una zona no es válida.')

            # Policy: include the outer boundary and hole boundaries, exclude hole interiors.
            if polygon.covers(point):
                matches.append(zone)

        if not matches:
            return result({
                'addressId': address['id'],
                'serviceable': False,
                'zone': None,
                'deliveryFeeMinor': None,
                'currency': 'UYU',
                'reason': 'OUTSIDE_SERVICE_AREA',
                'message': 'La dirección está fuera de las zonas de entrega de demostración.'
            })

        # Stable rule for overlapping zones: first zone ID in database order.
        zone = matches[0]

        return result({
            'addressId': address['id'],
            'serviceable': True,
            'zone': {'id': zone['id'], 'name': zone['name']},
            'deliveryFeeMinor': zone['delivery_fee_minor'],
            'currency': 'UYU',
            'reason': 'COVERED',
            'message': 'La dirección tiene cobertura de entrega de demostración.'
        })

    return {'tools': {'check_serviceability': check_serviceability}}
```

Save/reload the source. Both tools should remain discoverable. Each coverage call opens and closes its own bounded, read-only database connection. The Python worker itself persists. Unexpected database/geometry errors go through MCPack's private diagnostics; they are not converted into misleading business failures. Abort checks do not cancel an in-flight SQL statement; the statement timeout and runtime deadline bound it.

Coverage is independent of approval status: a pending/disabled customer can have a geographically covered address. Order placement will enforce account eligibility separately. This stage does not give the model a customer-switch tool.

## 4. Save named cases in Forge

Keep `DEMO_CUSTOMER_ID=customer-a`. The input is `{"address_id":"..."}` unless shown otherwise. Add each assertion separately using **Expected fields (JSON)** or capture the field from a successful result.

| Case/input | Expected outcome | Assertions/path |
| --- | --- | --- |
| `address-a` | Successful tool result | `/structuredContent/serviceable` = `true`; `/structuredContent/zone/id` = `"zone-a"`; `/structuredContent/deliveryFeeMinor` = `15000`; `/structuredContent/currency` = `"UYU"` |
| `address-a-zone-b` | Successful tool result | zone ID `"zone-b"`; fee `20000` |
| `address-a-boundary` | Successful tool result | serviceable `true`; zone ID `"zone-a"`; fee `15000` |
| `address-a-outside` | Successful tool result | serviceable `false`; zone `null`; fee `null`; reason `"OUTSIDE_SERVICE_AREA"` |
| `address-b` (owned by another customer) | MCP tool error | `/structuredContent/code` = `"ADDRESS_NOT_FOUND"` |
| `address-unknown` | MCP tool error | same code and message as another customer's address |
| `{}` | Input rejected before dispatch | Expected validation path `/address_id` |
| `{"address_id":""}` | Input rejected before dispatch | `/address_id` |
| `{"address_id":"address-a","customer_id":"customer-b"}` | Input rejected before dispatch | `/customer_id` |

Example **Expected fields (JSON)** for the first case:

```json
[
  {"path":"/structuredContent/serviceable","value":true},
  {"path":"/structuredContent/zone/id","value":"zone-a"},
  {"path":"/structuredContent/deliveryFeeMinor","value":15000},
  {"path":"/structuredContent/currency","value":"UYU"}
]
```

The outside-zone result is a successful business answer, not an exception. A missing/unowned address is an expected MCP tool error. A malformed argument fails schema validation before dispatch. See the [validation case guide](../testing.md#saving-validation-failures-in-forge) for the exact UI steps.

Reconnect Inspector and invoke both Node `list_products` and Python `check_serviceability`. The two successful calls demonstrate mixed-language consumption through one MCP endpoint. Try the other customer's address through Inspector too; the UI's local validator alone cannot prove ownership enforcement.

## 5. Verify and commit your Forge work

The committed Python module and all nine named cases have now been reviewed. Add the exact error-code/message assertions to the two tool-error cases using the [Inspector and case guide](../testing.md#reading-inspector-error-panels).

For repeatable command-line verification, use the [setup and troubleshooting steps](../testing.md#setup-and-troubleshooting). Run `npm ci --include=dev` at the repository root as well as installing native dependencies. Use the native virtual environment's interpreter for syntax checking: `./.venv/Scripts/python.exe -m py_compile coverage.py` from the source directory on Git Bash/Windows (`./.venv/bin/python` on Linux/macOS). `uv -m` is not valid.

The updated `npm run test:mcp` covers both Node and Python. Its temporary test manifest selects the platform interpreter without modifying your Forge manifest. CI now installs Python dependencies and seeds optional coverage addresses before testing.

Commit the updated `gas-mcp-server/native/gas-delivery/mcpack.json`, new Python module, `requirements.txt`, and cases saved in `gas-mcp-server/forge.cases.json`. Re-review the Node cases; their stock snapshots remain valid while no orders are written. Do not commit the virtual environment or credentials.

Done means all nine new cases pass, both runtimes work through Inspector, and the foreign-address result exposes no other-customer data. Then we add current-customer and order-history capabilities before the Strands walkthrough.

References: [MCPack Python contract](https://github.com/ModernSoftware/mcpack/blob/main/docs/python.md), [Forge native authoring](https://github.com/ModernSoftware/modern-mcp-forge/blob/v0.10.0/docs/native-authoring.md), [Shapely covers](https://shapely.readthedocs.io/en/stable/reference/shapely.covers.html), [Psycopg connection contexts](https://www.psycopg.org/psycopg3/docs/basic/usage.html).

Continue with [Workshop 3 — current customer and owned order history](03-customer-history.md).
