"""Deterministic local operator simulation; never registered as an agent tool."""
import argparse
from datetime import timedelta
import json
import math
import os
import sys
import time
from urllib.parse import urlsplit

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from shapely.geometry import Point, shape
if __package__:
    from .runtime import database_url, runtime_mode
else:
    from runtime import database_url, runtime_mode


def local_database():
    if runtime_mode() == 'aws-demo':
        return database_url()
    value = os.environ.get('DATABASE_URL', '')
    url = urlsplit(value)
    if (os.environ.get('APP_ENV') != 'local' or url.scheme != 'postgresql'
            or url.hostname != '127.0.0.1' or url.path != '/gas_delivery_demo'
            or url.username != 'demo' or url.password != 'demo_local_only'
            or url.query or url.fragment):
        raise ValueError('La simulación requiere la base local ficticia documentada.')
    return value


def distance(a, b):
    """Approximate metres at Montevideo's latitude; stable ordering, not navigation."""
    return math.hypot((a['latitude'] - b['latitude']) * 111320,
                      (a['longitude'] - b['longitude']) * 111320 * math.cos(math.radians(a['latitude'])))


def route_between(start, end):
    # Explicitly fictitious orthogonal route; no road/traffic service is implied.
    middle = (start['longitude'] + end['longitude']) / 2
    return [start, {'latitude': start['latitude'], 'longitude': middle},
            {'latitude': end['latitude'], 'longitude': middle}, end]


def position_at(route, progress):
    lengths = [distance(a, b) for a, b in zip(route, route[1:])]
    remaining = sum(lengths) * max(0, min(1, progress))
    for a, b, length in zip(route, route[1:], lengths):
        if length and remaining <= length:
            ratio = remaining / length
            return {key: round(a[key] + (b[key] - a[key]) * ratio, 6) for key in ['latitude', 'longitude']}
        remaining -= length
    return route[-1]


def event(db, order, status, moment):
    db.execute('UPDATE gas_demo.orders SET status=%s, updated_at=GREATEST(updated_at,%s) WHERE id=%s',
               (status, moment, order))
    db.execute('''INSERT INTO gas_demo.order_events
        SELECT %s, COALESCE(MAX(sequence),0)+1, %s, %s, %s
        FROM gas_demo.order_events WHERE order_id=%s''',
               (order, status, moment, 'Avance de entrega ficticia; no es GPS real.', order))


def advance(db, *, manual=False):
    """One transaction serializes all runners and locks selected orders/drivers."""
    with db.transaction():
        state = db.execute('SELECT * FROM gas_demo.simulation_state WHERE id FOR UPDATE').fetchone()
        if state['paused'] and not manual:
            return state['tick']
        tick = state['tick'] + 1
        base = db.execute("SELECT demo_now FROM gas_demo.demo_metadata WHERE scenario_id='montevideo-v1' AND synthetic").fetchone()
        if not base:
            raise ValueError('Falta el escenario ficticio.')
        moment = base['demo_now'] + timedelta(minutes=tick)
        active = db.execute('''SELECT a.*, o.status FROM gas_demo.delivery_assignments a
            JOIN gas_demo.orders o ON o.id=a.order_id WHERE NOT a.completed
            ORDER BY a.order_id FOR UPDATE OF a,o''').fetchall()
        for row in active:
            if row['status'] not in {'assigned', 'out_for_delivery'}:
                raise ValueError('Estado de entrega incompatible; revisa el escenario.')
            progress = min(1, max(0, (tick - row['departure_tick']) / (row['arrival_tick'] - row['departure_tick'])))
            position = position_at(row['route'], progress)
            if tick >= row['arrival_tick']:
                event(db, row['order_id'], 'delivered', moment)
            elif tick >= row['departure_tick'] and row['status'] == 'assigned':
                event(db, row['order_id'], 'out_for_delivery', moment)
            db.execute('''UPDATE gas_demo.delivery_assignments SET position=%s, progress=%s, completed=%s
                WHERE order_id=%s''', (Jsonb(position), progress, progress == 1, row['order_id']))
            if progress == 1:
                # A fresh delivery starts at a public fictitious depot, not another customer's door.
                # The two-tick return is abstracted, not a road route or a live driver location.
                db.execute('''UPDATE gas_demo.simulation_drivers SET position=depot, busy_until_tick=%s
                    WHERE id=%s''', (tick + 2, row['driver_id']))
            else:
                db.execute('UPDATE gas_demo.simulation_drivers SET position=%s WHERE id=%s',
                           (Jsonb(position), row['driver_id']))

        drivers = db.execute('''SELECT d.* FROM gas_demo.simulation_drivers d
            WHERE busy_until_tick <= %s AND NOT EXISTS
              (SELECT 1 FROM gas_demo.delivery_assignments a WHERE a.driver_id=d.id AND NOT a.completed)
            ORDER BY d.id FOR UPDATE OF d''', (tick,)).fetchall()
        # Only actual checkout orders participate. Preserve all 25 seed/history rows.
        orders = db.execute('''SELECT o.* FROM gas_demo.orders o
            JOIN gas_demo.order_requests r ON r.order_id=o.id
            JOIN gas_demo.customers c ON c.id=o.customer_id AND c.status='approved'
            WHERE o.status='confirmed' AND NOT EXISTS
              (SELECT 1 FROM gas_demo.delivery_assignments a WHERE a.order_id=o.id)
            ORDER BY o.created_at,o.id FOR UPDATE OF o''').fetchall()
        zones = db.execute('SELECT id, geometry FROM gas_demo.delivery_zones ORDER BY id').fetchall()
        for order in orders:
            address = order['address_snapshot']
            target = {key: address[key] for key in ['latitude', 'longitude']}
            zone = next((z for z in zones if shape(z['geometry']).covers(Point(target['longitude'], target['latitude']))), None)
            if not zone:
                continue
            # Orders already reserved stock at confirmation. Never deduct it again.
            items = db.execute('SELECT sku,quantity FROM gas_demo.order_items WHERE order_id=%s', (order['id'],)).fetchall()
            reservations = db.execute('SELECT sku,quantity FROM gas_demo.inventory_reservations WHERE order_id=%s', (order['id'],)).fetchall()
            if not items or sorted((i['sku'], i['quantity']) for i in items) != sorted((r['sku'], r['quantity']) for r in reservations):
                continue
            units = sum(item['quantity'] for item in items)
            candidates = [d for d in drivers if zone['id'] in d['zones'] and units <= d['capacity_units']]
            if not candidates:
                continue
            driver = min(candidates, key=lambda d: (distance(d['position'], target), d['id']))
            route = route_between(driver['position'], target)
            db.execute('''INSERT INTO gas_demo.delivery_assignments
                (order_id,driver_id,units,assigned_tick,departure_tick,arrival_tick,route,zone_geometry,position)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)''',
                       (order['id'], driver['id'], units, tick, tick + 1, tick + 9,
                        Jsonb(route), Jsonb(zone['geometry']), Jsonb(route[0])))
            event(db, order['id'], 'assigned', moment)
            drivers.remove(driver)
        db.execute('UPDATE gas_demo.simulation_state SET tick=%s, heartbeat_at=clock_timestamp() WHERE id', (tick,))
        return tick


def set_paused(db, paused):
    with db.transaction():
        db.execute('UPDATE gas_demo.simulation_state SET paused=%s, heartbeat_at=clock_timestamp() WHERE id', (paused,))


def main():
    parser = argparse.ArgumentParser(description='Operador local: un paso equivale a un minuto ficticio.')
    parser.add_argument('command', choices=['status', 'step', 'run', 'pause', 'resume'])
    args = parser.parse_args()
    with psycopg.connect(local_database(), autocommit=True, row_factory=dict_row, connect_timeout=5) as db:
        db.execute("SET statement_timeout='10s'")
        db.execute("SET lock_timeout='5s'")
        if args.command == 'run':
            # One runner holds a session lock; manual steps remain serialized in advance().
            if not db.execute('SELECT pg_try_advisory_lock(7171702) AS acquired').fetchone()['acquired']:
                raise ValueError('Ya hay un simulador ejecutándose.')
            try:
                set_paused(db, False)
                print('Simulación: un minuto ficticio cada dos segundos. Ctrl+C pausa y conserva el avance.', flush=True)
                while True:
                    advance(db)
                    time.sleep(2)
            except KeyboardInterrupt:
                pass
            finally:
                set_paused(db, True)
        elif args.command == 'step':
            advance(db, manual=True)
        elif args.command in {'pause', 'resume'}:
            set_paused(db, args.command == 'pause')
        state = db.execute('SELECT tick,paused,heartbeat_at FROM gas_demo.simulation_state WHERE id').fetchone()
        print(json.dumps(state, default=str))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, psycopg.Error):
        print('No se pudo ejecutar la simulación. Revisa la base local, db:migrate y el comando; consulta Workshop 10.', file=sys.stderr)
        sys.exit(1)
