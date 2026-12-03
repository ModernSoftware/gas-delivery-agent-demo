"""Trusted application checkout; never registered as an agent tool.

SQLite persists authorization before MCP mutation. Opaque browser ownership stays
separate from the server-selected demo customer. No signature reaches the browser.
"""
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone, timedelta

from client import DemoError, read_profile
from quotes import valid_quote

ERRORS = {
    'QUOTE_EXPIRED': 'La cotización venció. Solicita una nueva y vuelve a confirmarla.',
    'QUOTE_CHANGED': 'Cambió el precio o la entrega. Solicita una nueva cotización.',
    'INSUFFICIENT_STOCK': 'No hay existencias suficientes. Solicita una nueva cotización.',
    'PRODUCT_UNAVAILABLE': 'Un producto dejó de estar disponible.',
    'CUSTOMER_UNAVAILABLE': 'La cuenta no está aprobada para crear pedidos.',
    'ADDRESS_NOT_FOUND': 'La dirección ya no está disponible para este cliente.',
    'OUTSIDE_SERVICE_AREA': 'La dirección está fuera de cobertura.',
    'QUOTE_NOT_FOUND': 'La cotización ya no está disponible. Puede haberse reiniciado la base.',
    'QUOTE_ALREADY_USED': 'La cotización ya fue utilizada. Consulta tus pedidos antes de iniciar otra compra.',
    'CONFIRMATION_REQUIRED': 'No se pudo verificar la confirmación. Revisa la configuración del checkout.',
    'IDEMPOTENCY_CONFLICT': 'La solicitud no coincide con su clave original. Revisa el checkout.',
    'INVALID_INPUT': 'La solicitud de confirmación no tiene el formato esperado.'
}


def signature(secret, customer, quote, key):
    payload = json.dumps(['gas-checkout-v1', customer, quote['id'], quote['digest'], key], separators=(',', ':'))
    return hmac.new(bytes.fromhex(secret), payload.encode(), hashlib.sha256).hexdigest()


class Checkout:
    def __init__(self, client, customer_id, endpoint, secret, path):
        if not isinstance(secret, str) or not re.fullmatch('[a-f0-9]{64}', secret):
            raise DemoError('Configura CHECKOUT_SECRET antes de habilitar --checkout.')
        self.client, self.customer_id, self.endpoint, self.secret = client, customer_id, endpoint, secret
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.close(fd)
        except FileExistsError:
            pass
        with self.db() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS approvals (
                id TEXT PRIMARY KEY, owner TEXT NOT NULL, customer TEXT NOT NULL, endpoint TEXT NOT NULL,
                created REAL NOT NULL, quote TEXT NOT NULL, state TEXT NOT NULL,
                request_key TEXT UNIQUE, token TEXT, receipt TEXT, error TEXT)''')
            db.execute('CREATE INDEX IF NOT EXISTS approvals_owner ON approvals(owner, created DESC)')

    @contextmanager
    def db(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA synchronous=FULL')
        try:
            with db:
                yield db
        finally:
            db.close()

    @staticmethod
    def owner(token):
        return hashlib.sha256(token.encode()).hexdigest()

    def latest(self, owner):
        with self.db() as db:
            return db.execute('''SELECT * FROM approvals WHERE owner=? AND customer=? AND endpoint=?
                                 ORDER BY created DESC, rowid DESC LIMIT 1''',
                              (owner, self.customer_id, self.endpoint)).fetchone()

    def can_restore(self, token):
        return bool(re.fullmatch('[A-Za-z0-9_-]{43}', token or '') and self.latest(self.owner(token)))

    def current(self, owner):
        row = self.latest(owner)
        if row is None or row['state'] == 'discarded':
            return None
        q = json.loads(row['quote'])
        state = row['state']
        if state == 'quoted' and datetime.fromisoformat(q['expiresAt']) <= datetime.now(timezone.utc):
            state = 'expired'
        # Explicit whitelist: neither digest, customer ID, request key nor token is public.
        return {'reviewId': row['id'], 'state': state, 'quote': {
            'id': q['id'], 'expiresAt': q['expiresAt'], 'address': q['address'], 'zone': q['zone'],
            'items': q['items'], 'currency': 'UYU', 'subtotalMinor': q['subtotalMinor'],
            'deliveryFeeMinor': q['deliveryFeeMinor'], 'totalMinor': q['totalMinor'],
            'paymentMode': 'cash_on_delivery'
        }, 'receipt': json.loads(row['receipt']) if row['receipt'] else None,
            'error': ERRORS.get(row['error']) if row['error'] else None}

    def unresolved(self, owner):
        row = self.latest(owner)
        return row is not None and row['state'] == 'submitted'

    def offer(self, owner, quote):
        q = valid_quote(quote, self.customer_id)
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            pending = db.execute("SELECT 1 FROM approvals WHERE owner=? AND customer=? AND endpoint=? AND state='submitted'",
                                 (owner, self.customer_id, self.endpoint)).fetchone()
            if pending:
                raise DemoError('Recupera primero el resultado de la solicitud confirmada.')
            db.execute("UPDATE approvals SET state='discarded' WHERE owner=? AND customer=? AND endpoint=? AND state='quoted'",
                       (owner, self.customer_id, self.endpoint))
            db.execute('INSERT INTO approvals (id,owner,customer,endpoint,created,quote,state) VALUES (?,?,?,?,?,?,?)',
                       (secrets.token_urlsafe(24), owner, self.customer_id, self.endpoint, time.time(),
                        json.dumps(q, ensure_ascii=False), 'quoted'))
        return self.current(owner)

    def discard(self, owner, review_id=None):
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('''SELECT * FROM approvals WHERE owner=? AND customer=? AND endpoint=?
                                ORDER BY created DESC, rowid DESC LIMIT 1''', (owner, self.customer_id, self.endpoint)).fetchone()
            if row and row['state'] == 'submitted':
                raise DemoError('Recupera primero el resultado de la solicitud confirmada.')
            if review_id is not None and (not row or row['id'] != review_id or row['state'] != 'quoted'):
                raise DemoError('La tarjeta ya no corresponde a una cotización pendiente.')
            if row and row['state'] == 'quoted':
                db.execute("UPDATE approvals SET state='discarded' WHERE id=?", (row['id'],))
        return self.current(owner)

    def confirm(self, owner, review_id):
        # Refresh identity before issuing OR replaying a write. Browser IDs never select it.
        if read_profile(self.client)['customer']['customerId'] != self.customer_id:
            raise DemoError('El cliente del servidor cambió. Reinicia la web antes de continuar.')
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('''SELECT * FROM approvals WHERE owner=? AND customer=? AND endpoint=?
                                ORDER BY created DESC, rowid DESC LIMIT 1''', (owner, self.customer_id, self.endpoint)).fetchone()
            if not row or row['id'] != review_id or row['state'] in {'discarded', 'rejected'}:
                raise DemoError('Esta tarjeta ya no está disponible para confirmar.')
            if row['state'] == 'done':
                return self.current(owner)
            q = valid_quote(json.loads(row['quote']), self.customer_id)
            recovering = row['state'] == 'submitted'
            if row['state'] == 'quoted':
                if datetime.fromisoformat(q['expiresAt']) <= datetime.now(timezone.utc):
                    raise DemoError('La cotización venció. Solicita una nueva y vuelve a confirmarla.')
                key = str(uuid.uuid4())
                token = signature(self.secret, self.customer_id, q, key)
                db.execute("UPDATE approvals SET state='submitted',request_key=?,token=? WHERE id=?",
                           (key, token, review_id))
            else:
                key, token = row['request_key'], row['token']
        # COMMIT above is mandatory before this call. Unknown outcomes retain the exact request.
        try:
            result = self.client.call_tool_sync('application-checkout', 'create_order', {
                'quote_id': q['id'], 'idempotency_key': key, 'confirmation_token': token
            }, read_timeout_seconds=timedelta(seconds=30))
            data = result.get('structuredContent')
            if result.get('status') == 'success':
                order = data['order']
                if (not re.fullmatch('ORD-DEMO-[0-9]{4}', order['id'])
                        or not re.fullmatch('SEG-DEMO-[0-9]{4}', order['trackingNumber'])
                        or order['currency'] != 'UYU' or type(order['totalMinor']) is not int
                        or order['totalMinor'] != q['totalMinor'] or order['status'] not in {'confirmed', 'assigned', 'out_for_delivery', 'delivered', 'cancelled'}):
                    raise ValueError('Invalid receipt')
                receipt = {key: order[key] for key in ['id', 'trackingNumber', 'status', 'totalMinor', 'currency']}
                with self.db() as db:
                    db.execute("UPDATE approvals SET state='done',receipt=?,error=NULL WHERE id=?", (json.dumps(receipt), review_id))
            elif isinstance(data, dict) and data.get('code') in ERRORS:
                with self.db() as db:
                    # Never overwrite a concurrent successful recovery with an error.
                    # A later error cannot prove an earlier lost response did not commit
                    # (for example, account status or signing configuration changed).
                    db.execute("UPDATE approvals SET state=?,error=? WHERE id=? AND state='submitted'",
                               ('submitted' if recovering else 'rejected', data['code'], review_id))
        except Exception:
            # Do not log raw exceptions or the signed arguments. Recovery is explicit.
            pass
        return self.current(owner)
