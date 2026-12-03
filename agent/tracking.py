"""Read-only tracking through MCP. Polling never invokes a model or simulation command."""
import copy
from datetime import datetime, timedelta
import math
import re

REFERENCE = re.compile(r'(ORD|SEG)-DEMO-[0-9]{4}\Z')
TRACKING_STATES = {'confirmed', 'assigned', 'out_for_delivery', 'delivered', 'cancelled'}


def valid_tracking(value, reference=None):
    data = copy.deepcopy(value)
    if (not isinstance(data, dict) or data.get('synthetic') is not True
            or not re.fullmatch(r'ORD-DEMO-[0-9]{4}', data.get('orderId', ''))
            or data.get('trackingNumber') != 'SEG' + data['orderId'][3:]
            or data.get('status') not in TRACKING_STATES
            or data.get('reason') not in {'historical', 'waiting', 'scheduled'}
            or (reference and reference not in {data['orderId'], data['trackingNumber']})):
        raise ValueError('Invalid tracking')
    simulation = data['simulation']
    if (type(simulation['tick']) is not int or simulation['tick'] < 0
            or type(simulation['paused']) is not bool or type(simulation['stale']) is not bool):
        raise ValueError('Invalid clock')
    for field in ['now', 'updatedAt']:
        if datetime.fromisoformat(simulation[field]).tzinfo is None:
            raise ValueError('Invalid timestamp')

    def point(p):
        for key, limit in [('latitude', 90), ('longitude', 180)]:
            if type(p[key]) not in {int, float} or not math.isfinite(p[key]) or abs(p[key]) > limit:
                raise ValueError('Invalid position')

    delivery = data['delivery']
    if delivery is not None:
        if data['reason'] != 'scheduled' or data['status'] not in {'assigned', 'out_for_delivery', 'delivered'}:
            raise ValueError('Invalid assignment')
        if not 2 <= len(delivery['route']) <= 32:
            raise ValueError('Invalid route')
        for p in [delivery['position'], delivery['destination'], *delivery['route']]:
            point(p)
        if (type(delivery['progress']) not in {int, float} or not 0 <= delivery['progress'] <= 1
                or type(delivery['remainingSimulatedMinutes']) is not int or delivery['remainingSimulatedMinutes'] < 0):
            raise ValueError('Invalid progress')
        for value in [delivery['driver']['id'], delivery['driver']['name'], delivery['destination']['label']]:
            if not isinstance(value, str) or not 1 <= len(value) <= 300:
                raise ValueError('Invalid label')
        for field in ['assignedAt', 'departureAt', 'scheduledArrival']:
            if datetime.fromisoformat(delivery[field]).tzinfo is None:
                raise ValueError('Invalid schedule')
        zone = delivery['zone']
        if zone['type'] != 'Polygon' or len(zone['coordinates']) != 1 or not 4 <= len(zone['coordinates'][0]) <= 64:
            raise ValueError('Invalid zone')
        for longitude, latitude in zone['coordinates'][0]:
            point({'latitude': latitude, 'longitude': longitude})
    elif data['reason'] == 'scheduled':
        raise ValueError('Missing assignment')
    return data


def tracking_view(value):
    from presentation import label, local_time, status
    data = valid_tracking(value)
    sim = data['simulation']
    lines = [f"Seguimiento de {data['orderId']}: {status(data['status'])}.",
             f"Reloj simulado: {local_time(sim['now'])}."]
    if sim['paused']:
        lines.append('La simulación está pausada. El operador puede avanzar pasos manualmente.')
    elif sim['stale']:
        lines.append('La posición está desactualizada: el simulador dejó de informar. No es seguimiento en vivo.')
    if data['delivery'] is None:
        lines.append('Pedido histórico: no tiene ruta simulada.' if data['reason'] == 'historical' else
                     'Esperando asignación compatible con zona, capacidad y disponibilidad. No hay hora de llegada.')
    else:
        delivery = data['delivery']
        lines.append(f"Repartidor ficticio: {label(delivery['driver']['name'])}. Avance: {round(delivery['progress'] * 100)}%.")
        if data['status'] == 'delivered':
            lines.append('Entrega simulada completada. El mapa conserva el destino de este pedido, no la ruta siguiente del repartidor.')
        else:
            lines.append(f"Llegada programada en el escenario: {local_time(delivery['scheduledArrival'])}; "
                         f"faltan {delivery['remainingSimulatedMinutes']} minutos simulados. No es una ETA real.")
        lines.append('Puedes abrir el mapa de seguimiento sin nuevas llamadas al modelo.')
    lines.append('Ruta y coordenadas ficticias; no hay GPS, tráfico ni entregas reales.')
    return '\n'.join(lines)


class Tracking:
    def __init__(self, client, customer_id):
        self.client = client
        self.customer_id = customer_id

    def read(self, reference):
        from client import DemoError, read_profile
        if not isinstance(reference, str) or not REFERENCE.fullmatch(reference):
            raise DemoError('Indica un número ORD-DEMO-0000 o SEG-DEMO-0000 válido.')
        if read_profile(self.client)['customer']['customerId'] != self.customer_id:
            raise DemoError('El cliente del servidor cambió. Reinicia la web antes de consultar.')
        result = self.client.call_tool_sync('map-tracking', 'get_order_tracking', {'reference': reference},
                                            read_timeout_seconds=timedelta(seconds=10))
        if result.get('status') != 'success':
            from presentation import BUSINESS_ERRORS
            code = result.get('structuredContent', {}).get('code')
            raise DemoError(BUSINESS_ERRORS.get(code, 'No se pudo consultar el seguimiento. Revisa Forge y la base local.'))
        try:
            return valid_tracking(result['structuredContent'], reference)
        except (KeyError, TypeError, ValueError, OverflowError):
            raise DemoError('El seguimiento no tiene un formato verificable.') from None
