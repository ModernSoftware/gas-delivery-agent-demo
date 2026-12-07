"""Validate and display server quotes without trusting model prose."""
import copy
from datetime import datetime
import re

from presentation import amount, label, local_time

UUID = re.compile(r'[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}\Z')
CHECKOUT_NOTICE = ('Datos y entregas ficticios. Una cotización no crea pedidos ni reserva existencias. '
                   'Solo el botón de confirmación puede enviar un pedido; pago al entregar, sin cobros en línea.')


def quote_request_help(profile):
    """A controlled next step using the freshly verified own profile, never model prose."""
    customer = profile['customer']
    if customer.get('status') != 'approved':
        return 'La cuenta no está aprobada para cotizar o crear pedidos.'
    lines = [f"Esta consulta todavía no generó una nueva cotización para {label(customer['displayName'])}.",
             'Para prepararla, indica el producto y cuántas unidades necesitas. Puedes usar el SKU del catálogo.']
    addresses = profile.get('addresses', [])
    if not addresses:
        lines.append('No hay una dirección guardada en tu perfil. Se necesita una antes de cotizar.')
    elif len(addresses) == 1:
        address = addresses[0]
        lines.append(f"Tu dirección guardada es {label(address['label'])} [{label(address['id'])}]. "
                     'Puedes decir «mi dirección» para usarla.')
    else:
        lines.append('Indica cuál de tus direcciones guardadas quieres usar:')
        lines.extend(f"- {label(address['label'])} [{label(address['id'])}]." for address in addresses)
    lines.append('Si ya diste esos datos, vuelve a pedir «Cotiza [cantidad] de [SKU] para [dirección]». '
                 'El pedido solo se enviará cuando revises la cotización y pulses su botón de confirmación.')
    return '\n'.join(lines)


def valid_quote(value, customer_id):
    q = copy.deepcopy(value)
    if (not isinstance(q, dict) or q.get('customerId') != customer_id
            or not isinstance(q.get('id'), str) or not UUID.fullmatch(q['id'])
            or not isinstance(q.get('digest'), str) or not re.fullmatch('[a-f0-9]{64}', q['digest'])
            or q.get('currency') != 'UYU' or q.get('paymentMode') != 'cash_on_delivery'):
        raise ValueError('Invalid quote')
    if datetime.fromisoformat(q['expiresAt']).tzinfo is None:
        raise ValueError('Invalid expiry')
    for field in ['subtotalMinor', 'deliveryFeeMinor', 'totalMinor']:
        if type(q[field]) is not int or not 0 <= q[field] <= 2147483647:
            raise ValueError('Invalid amount')
    if q['subtotalMinor'] + q['deliveryFeeMinor'] != q['totalMinor']:
        raise ValueError('Invalid total')
    for value in [q['address']['id'], q['address']['label'], q['zone']['id'], q['zone']['name']]:
        if not isinstance(value, str) or not 1 <= len(value) <= 300:
            raise ValueError('Invalid address/zone')
    if not isinstance(q['items'], list) or not 1 <= len(q['items']) <= 10:
        raise ValueError('Invalid items')
    seen = set()
    for item in q['items']:
        if (not isinstance(item, dict) or not isinstance(item.get('sku'), str) or not re.fullmatch('[A-Z0-9-]{1,50}', item['sku'])
                or item['sku'] in seen or type(item.get('quantity')) is not int or not 1 <= item['quantity'] <= 10
                or type(item.get('unitPriceMinor')) is not int or item['unitPriceMinor'] < 0
                or type(item.get('lineTotalMinor')) is not int
                or item['lineTotalMinor'] != item['quantity'] * item['unitPriceMinor']
                or not isinstance(item.get('productName'), str) or not 1 <= len(item['productName']) <= 300):
            raise ValueError('Invalid item')
        seen.add(item['sku'])
    if sum(item['lineTotalMinor'] for item in q['items']) != q['subtotalMinor']:
        raise ValueError('Invalid subtotal')
    return q


def quote_view(q):
    lines = [f"Cotización para {label(q['address']['label'])} [{label(q['address']['id'])}]:"]
    lines.extend(f"- {item['quantity']} × {label(item['productName'])}: {amount(item['lineTotalMinor'])}." for item in q['items'])
    lines.extend([f"Productos: {amount(q['subtotalMinor'])}; envío: {amount(q['deliveryFeeMinor'])}.",
                  f"Total: {amount(q['totalMinor'])}. Pago en efectivo al entregar.",
                  f"Vence: {local_time(q['expiresAt'])}, según el reloj real.",
                  'Revisa la tarjeta y pulsa Confirmar pedido ficticio si deseas enviarlo.'])
    return '\n'.join(lines)
