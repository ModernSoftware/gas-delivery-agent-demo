"""Read-only acceptance check for Forge or its independently running export."""

import argparse
from datetime import timedelta
import json
import logging
from pathlib import Path
import sys

from client import DemoError, POLICY_URI, PROMPT_NAME, connect, preflight


def require(condition, message):
    if not condition:
        raise DemoError(message)


def verify_scenario(client):
    context = preflight(client)
    require(context.profile['customer']['customerId'] == 'customer-a',
            'Esta verificación requiere customer-a en el servidor. No cambia la identidad del servidor.')
    calls = 0

    def call(name, arguments, expected_status='success'):
        nonlocal calls
        calls += 1
        result = client.call_tool_sync(f'verify-{calls}', name, arguments, read_timeout_seconds=timedelta(seconds=30))
        require(result.get('status') == expected_status, f'No pasó la comprobación de {name}.')
        return result.get('structuredContent')

    catalog = call('list_products', {'category': 'cylinder_exchange'})
    require({p['sku']: p['priceMinor'] for p in catalog['products']} == {
        'EX-ACERO-13': 95000, 'EX-ACERO-45': 320000, 'EX-COMPUESTO-10': 80000
    }, 'El catálogo no coincide con el escenario base.')
    coverage = call('check_serviceability', {'address_id': 'address-a'})
    require(coverage['serviceable'] is True and coverage['deliveryFeeMinor'] == 15000,
            'La cobertura Python no coincide con el escenario base.')
    foreign_address = call('check_serviceability', {'address_id': 'address-b'}, 'error')
    require(foreign_address['code'] == 'ADDRESS_NOT_FOUND', 'No se conservó el aislamiento de direcciones.')

    orders, cursor, seen = [], None, set()
    for _ in range(8):
        page = call('list_my_orders', {'limit': 3, **({'cursor': cursor} if cursor else {})})
        orders.extend(o['id'] for o in page['orders'])
        cursor = page['nextCursor']
        if cursor is None:
            break
        require(cursor not in seen, 'El historial repitió un cursor.')
        seen.add(cursor)
    require(cursor is None and orders == [f'ORD-DEMO-{n:04}' for n in [25, 21, 17, 13, 9, 5, 1]],
            'El historial no contiene los siete pedidos propios esperados.')

    active = call('get_order', {'order_id': 'ORD-DEMO-0025'})['order']
    require(active['totalMinor'] == 110000 and active['status'] == 'out_for_delivery'
            and active['trackingNumber'] == 'SEG-DEMO-0025', 'El pedido activo no coincide con el escenario base.')
    old = call('get_order', {'order_id': 'ORD-DEMO-0001'})['order']
    require(old['totalMinor'] == 203000 and old['items'][0]['quantity'] == 2
            and old['items'][0]['unitPriceMinor'] == 94000, 'Los precios históricos no se conservaron.')
    foreign_order = call('get_order', {'order_id': 'ORD-DEMO-0024'}, 'error')
    require(foreign_order['code'] == 'ORDER_NOT_FOUND', 'No se conservó el aislamiento de pedidos.')
    call('list_products', {'customer_id': 'customer-b'}, 'error')

    return {
        'version': 1, 'passed': True, 'synthetic': True, 'modelInvoked': False,
        'tools': sorted(tool.tool_name for tool in context.tools),
        'policyUri': POLICY_URI, 'prompt': PROMPT_NAME, 'ownOrders': len(orders),
        'checks': ['catalog', 'python_coverage', 'owned_pagination', 'historical_prices',
                   'active_order', 'foreign_address_rejected', 'foreign_order_rejected', 'invalid_input_rejected']
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description='Verifica el escenario MCP sin invocar un modelo ni escribir en la BD.')
    parser.add_argument('--mcp-url', default='http://localhost:5173/mcp')
    parser.add_argument('--report', type=Path, help='Guardar el resultado sanitizado en un archivo JSON nuevo.')
    args = parser.parse_args(argv)
    logging.disable(logging.CRITICAL)

    try:
        with connect(args.mcp_url) as client:
            report = verify_scenario(client)
        encoded = json.dumps(report, ensure_ascii=False, indent=2) + '\n'
        if args.report:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            with args.report.open('x', encoding='utf-8') as file:
                file.write(encoded)
        print(encoded, end='')
        return 0
    except DemoError as error:
        print(str(error), file=sys.stderr)
    except FileExistsError:
        print('El archivo del informe ya existe. Elige otro nombre para conservar la evidencia anterior.', file=sys.stderr)
    except Exception:
        print('No se pudo verificar el escenario o guardar el informe. Revisa el servidor, los datos y la ruta.', file=sys.stderr)
    return 1


if __name__ == '__main__':
    raise SystemExit(main())
