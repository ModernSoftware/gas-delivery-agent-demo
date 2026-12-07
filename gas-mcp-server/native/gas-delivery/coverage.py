import json
import os
from urllib.parse import urlsplit

import psycopg
from psycopg.rows import dict_row
from shapely.geometry import Point, shape
from services.identity import IdentityError, identity_mode, resolve_customer


def create_worker(context):
    if os.environ.get('APP_ENV') != 'local':
        raise RuntimeError('Este ejemplo requiere APP_ENV=local.')

    mode = identity_mode()
    fixed_customer = os.environ.get('DEMO_CUSTOMER_ID')

    if mode == 'local' and fixed_customer not in {f'customer-{letter}' for letter in 'abcde'}:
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
            try:
                customer_id = resolve_customer(connection, mode, fixed_customer, call)
            except IdentityError as error:
                return result({'code': error.code, 'message': str(error)}, is_error=True)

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
