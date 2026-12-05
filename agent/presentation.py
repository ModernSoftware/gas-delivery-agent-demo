"""Spanish views of MCP facts. Model prose is never the source of a receipt."""

import re
from datetime import datetime
from zoneinfo import ZoneInfo

ZONE = ZoneInfo('America/Montevideo')
NOTICE = 'Datos y entregas ficticios. Esta etapa solo permite consultas; no crea, cancela ni cobra pedidos.'
NO_ETA = 'No hay una hora estimada de llegada ni GPS en vivo en esta demostración.'
STATUSES = {
    'confirmed': 'Confirmado', 'assigned': 'Repartidor simulado asignado',
    'out_for_delivery': 'En reparto', 'delivered': 'Entregado', 'cancelled': 'Cancelado'
}
ACTIVE_STATUSES = frozenset({'confirmed', 'assigned', 'out_for_delivery'})
BUSINESS_ERRORS = {
    'ORDER_NOT_FOUND': 'No se encontró ese pedido entre tus pedidos.',
    'ADDRESS_NOT_FOUND': 'No se encontró esa dirección entre tus direcciones guardadas.',
    'INVALID_CURSOR': 'La página solicitada no está disponible para tus pedidos.',
    'CUSTOMER_NOT_FOUND': 'No se encontró el cliente configurado.',
    'CUSTOMER_DISABLED': 'La cuenta está deshabilitada para consultar pedidos.',
    'CUSTOMER_UNAVAILABLE': 'La cuenta no está aprobada para cotizar o crear pedidos.',
    'PRODUCT_UNAVAILABLE': 'Uno de los productos no está disponible. Consulta el catálogo actualizado.',
    'INSUFFICIENT_STOCK': 'No hay existencias suficientes para esa cantidad.',
    'OUTSIDE_SERVICE_AREA': 'La dirección está fuera de la cobertura de demostración.',
    'INVALID_INPUT': 'Revisa la dirección, los productos y las cantidades de la solicitud.'
}


def without_thinking(text):
    """Remove complete/nested blocks; discard an unfinished block through EOF.

    This is a display operation only. Provider conversation messages are untouched.
    An orphan closing tag discards its preceding text rather than exposing it.
    """
    output = []
    position = 0
    depth = 0

    for tag in re.finditer(r'<\s*(/?)\s*(?:thinking|think)\b[^>]*(?:>|$)', text, re.IGNORECASE):
        if depth == 0:
            output.append(text[position:tag.start()])
        if tag.group(1):
            if depth == 0:
                output = []
            depth = max(0, depth - 1)
        else:
            depth += 1
        position = tag.end()

    if depth == 0:
        output.append(text[position:])

    # A generation truncated in the tag name must not leave a partial marker.
    return re.sub(r'<\s*/?\s*thi\w*$', '', ''.join(output), flags=re.IGNORECASE).strip()


def label(value):
    if not isinstance(value, str):
        raise ValueError('Expected text')
    return ' '.join(without_thinking(value).split())


def amount(minor, currency='UYU'):
    if type(minor) is not int or minor < 0 or currency != 'UYU':
        raise ValueError('Invalid money')
    whole, cents = divmod(minor, 100)
    return 'UYU ' + f'{whole:,}'.replace(',', '.') + f',{cents:02d}'


def local_time(value):
    moment = datetime.fromisoformat(value)
    if moment.tzinfo is None:
        raise ValueError('Timestamp needs an offset')
    return moment.astimezone(ZONE).strftime('%d/%m/%Y %H:%M') + ' (Montevideo)'


def status(value):
    return STATUSES.get(value, 'Estado no reconocido')


def order_view(order):
    currency = order['currency']
    if order['subtotalMinor'] + order['deliveryFeeMinor'] != order['totalMinor']:
        raise ValueError('Inconsistent total')
    lines = [
        f"Pedido {label(order['id'])}: {status(order['status'])}.",
        f"Seguimiento: {label(order['trackingNumber'])}.",
        f"Creado: {local_time(order['createdAt'])}.",
        f"Productos: {amount(order['subtotalMinor'], currency)}; envío: {amount(order['deliveryFeeMinor'], currency)}.",
        f"Total: {amount(order['totalMinor'], currency)}.",
        f"Dirección guardada: {label(order['addressSnapshot']['label'])}."
    ]
    payment = {'due': 'Pendiente', 'collected_simulated': 'Cobrado (simulado)', 'void': 'Anulado'}
    mode = 'Efectivo al entregar' if order['paymentMode'] == 'cash_on_delivery' else 'No disponible'
    lines.append(f"Pago: {mode}. Estado: {payment.get(order['paymentStatus'], 'No disponible')}.")
    subtotal = 0
    for item in order['items']:
        if type(item['quantity']) is not int or item['quantity'] < 1:
            raise ValueError('Invalid quantity')
        if item['quantity'] * item['unitPriceMinor'] != item['lineTotalMinor']:
            raise ValueError('Inconsistent line')
        subtotal += item['lineTotalMinor']
        lines.append(f"- {label(item['productName'])}: {item['quantity']} × {amount(item['unitPriceMinor'], currency)}"
                     f" = {amount(item['lineTotalMinor'], currency)} (precio guardado).")
    if subtotal != order['subtotalMinor']:
        raise ValueError('Inconsistent subtotal')
    lines.append('Eventos registrados:')
    lines.extend(f"- {local_time(event['occurredAt'])}: {status(event['status'])}." for event in order['events'])
    lines.append(NO_ETA)
    return '\n'.join(lines)


def history_view(data, history, active_only=False):
    orders = data['orders']
    complete = data['nextCursor'] is None and not history.get('partial')
    if active_only:
        complete = complete and not history.get('from_cursor')
        complete = complete and all(order['status'] in STATUSES for order in orders)
        orders = [order for order in orders if order['status'] in ACTIVE_STATUSES]
        heading = f"Pedidos en curso verificados: {len(orders)}." if complete else (
            f"Pedidos en curso encontrados en la parte consultada: {len(orders)}."
        )
        if not orders:
            heading = ('No tienes pedidos en curso en el historial completo consultado.' if complete else
                       'No se encontraron pedidos en curso en la parte consultada; no se puede confirmar que no haya otros.')
        lines = [heading]
        lines.extend(f"- {label(order['id'])} · {status(order['status'])} · "
                     f"{amount(order['totalMinor'], order['currency'])} · {local_time(order['createdAt'])}."
                     for order in orders)
        if not complete:
            lines.append('El historial no está completo o contiene estados no reconocidos; el resultado es parcial.')
        lines.append(NO_ETA)
        return '\n'.join(lines)
    scope = 'desde la página solicitada' if history.get('from_cursor') else 'de tus pedidos'
    heading = f"Historial {'completo' if complete else 'parcial'} {scope}: {len(orders)} pedidos."
    lines = [heading]
    for order in orders:
        lines.append(f"- {label(order['id'])} · {status(order['status'])} · "
                     f"{amount(order['totalMinor'], order['currency'])} · {local_time(order['createdAt'])}.")
    if not complete:
        lines.append('La consulta se detuvo por un límite o un problema de paginación; el historial no está completo.')
    return '\n'.join(lines)


def fact_view(name, data, history, active_only=False):
    if name == 'get_order_tracking':
        from tracking import tracking_view
        return tracking_view(data)
    if name == 'get_order':
        return order_view(data['order'])
    if name == 'list_my_orders':
        return history_view(data, history, active_only)
    if name == 'list_products':
        lines = ['Catálogo consultado (precios en UYU):']
        for product in data['products']:
            lines.append(f"- {label(product['name'])} [{label(product['sku'])}]: "
                         f"{amount(product['priceMinor'], data['currency'])}; disponibles: {product['available']}.")
        if not data['products']:
            lines.append('No hay productos en la categoría consultada.')
        return '\n'.join(lines)
    if name == 'check_serviceability':
        address = label(data['addressId'])
        if data['serviceable'] is True:
            return (f"Tu dirección {address} tiene cobertura de demostración. "
                    f"Costo de envío: {amount(data['deliveryFeeMinor'], data['currency'])}.\n"
                    'La cobertura no habilita la creación de pedidos en esta etapa.')
        if data['serviceable'] is False:
            return f'Tu dirección {address} está fuera de la zona de cobertura de demostración.'
        raise ValueError('Invalid coverage')
    if name == 'get_my_profile':
        customer = data['customer']
        lines = [f"Cliente: {label(customer['displayName'])} · {label(customer['customerNumber'])}.",
                 f"Fecha de referencia: {local_time(data['demoNow'])}."]
        lines.extend(f"- {label(address['id'])}: {label(address['label'])}." for address in data['addresses'])
        return '\n'.join(lines)
    raise ValueError('Unknown view')


def render_facts(records, *, active_only=False, customer=None):
    """Only this question's tool evidence is eligible for a factual response."""
    if not records:
        return None
    parts = []
    for index, record in enumerate(records):
        name, result = record['name'], record['result']
        data = result.get('structuredContent')
        if result.get('status') != 'success':
            code = data.get('code') if isinstance(data, dict) else None
            if isinstance(code, str) and code in BUSINESS_ERRORS:
                parts.append(BUSINESS_ERRORS[code])
            elif not any(r['name'] == name and r['result'].get('status') == 'success' for r in records[index + 1:]):
                parts.append('No se pudo completar una consulta. Revisa la categoría del error con --trace.')
            continue
        # A profile used to discover addresses need not become a second receipt.
        if name == 'get_my_profile' and any(r['name'] != name and r['result'].get('status') == 'success' for r in records):
            continue
        try:
            history = record.get('history', {'from_cursor': bool(record.get('arguments', {}).get('cursor'))})
            part = fact_view(name, data, history, active_only)
        except (KeyError, TypeError, ValueError, OverflowError):
            part = 'La herramienta devolvió datos que no se pudieron presentar de forma fiable.'
        if part not in parts:
            parts.append(part)
    if customer is not None and any(r['name'] != 'list_products' for r in records):
        parts.insert(0, f"Cliente seleccionado: {label(customer['displayName'])} · {label(customer['customerNumber'])}. "
                     'Estas consultas solo corresponden a este cliente.')
    return '\n\n'.join(parts + [NOTICE])
