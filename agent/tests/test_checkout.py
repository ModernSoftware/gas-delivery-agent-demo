"""Application authorization and durable recovery, without a model or database server."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import copy
import json
from pathlib import Path
import secrets
import sys
import tempfile
import unittest
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from checkout import Checkout, signature
from client import DemoError
from quotes import valid_quote


def quote():
    return {'id': str(uuid.uuid4()), 'customerId': 'customer-a', 'digest': 'ab' * 32,
            'expiresAt': (datetime.now(timezone.utc) + timedelta(minutes=10)).isoformat(),
            'address': {'id': 'address-a', 'label': 'Casa ficticia A'},
            'zone': {'id': 'zone-a', 'name': 'Zona ficticia A'},
            'items': [{'sku': 'EX-ACERO-13', 'productName': 'Cambio de garrafa', 'quantity': 1,
                       'unitPriceMinor': 95000, 'lineTotalMinor': 95000}],
            'currency': 'UYU', 'subtotalMinor': 95000, 'deliveryFeeMinor': 15000,
            'totalMinor': 110000, 'paymentMode': 'cash_on_delivery'}


class PrivateClient:
    def __init__(self):
        self.calls = []
        self.customer = 'customer-a'
        self.error = None
        self.fail = False

    def call_tool_sync(self, request, name, arguments, **kwargs):
        if name == 'get_my_profile':
            return {'status': 'success', 'structuredContent': {'customer': {
                'customerId': self.customer, 'customerNumber': 'CLI-DEMO-0001', 'displayName': 'Ana Demo'}}}
        self.calls.append(copy.deepcopy(arguments))
        if self.fail:
            raise ConnectionError('private-error-and-signed-arguments')
        if self.error:
            return {'status': 'error', 'structuredContent': {'code': self.error, 'message': 'private-detail'}}
        return {'status': 'success', 'structuredContent': {'order': {
            'id': 'ORD-DEMO-0026', 'trackingNumber': 'SEG-DEMO-0026', 'status': 'confirmed',
            'currency': 'UYU', 'totalMinor': 110000}}}


class CheckoutTests(unittest.TestCase):
    def setUp(self):
        self.directory = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(self.directory) / 'approvals.sqlite3'
        self.secret = secrets.token_hex(32)
        self.client = PrivateClient()
        self.checkout = self.controller()
        self.cookie = secrets.token_urlsafe(32)
        self.owner = Checkout.owner(self.cookie)

    def controller(self, endpoint='http://localhost:5173/mcp'):
        return Checkout(self.client, 'customer-a', endpoint, self.secret, self.path)

    def test_no_write_until_confirmation_and_no_signature_in_public_state(self):
        q = quote()
        card = self.checkout.offer(self.owner, q)
        self.assertEqual(self.client.calls, [])
        self.assertNotIn('digest', json.dumps(card))
        self.assertNotIn('customerId', json.dumps(card))
        result = self.checkout.confirm(self.owner, card['reviewId'])
        self.assertEqual(result['state'], 'done')
        args = self.client.calls[0]
        self.assertEqual(args['confirmation_token'], signature(self.secret, 'customer-a', q, args['idempotency_key']))
        self.assertNotIn(args['confirmation_token'], json.dumps(result))
        self.checkout.confirm(self.owner, card['reviewId'])
        self.assertEqual(len(self.client.calls), 1)

    def test_expired_foreign_discarded_and_replaced_reviews_cannot_write(self):
        old = self.checkout.offer(self.owner, quote())
        card = self.checkout.offer(self.owner, quote())
        for owner, review in [('other-browser', card['reviewId']), (self.owner, old['reviewId'])]:
            with self.assertRaises(DemoError):
                self.checkout.confirm(owner, review)
        self.checkout.discard(self.owner, card['reviewId'])
        with self.assertRaises(DemoError):
            self.checkout.confirm(self.owner, card['reviewId'])
        expired = quote()
        expired['expiresAt'] = (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()
        card = self.checkout.offer(self.owner, expired)
        self.assertEqual(card['state'], 'expired')
        with self.assertRaisesRegex(DemoError, 'venció'):
            self.checkout.confirm(self.owner, card['reviewId'])
        self.assertEqual(self.client.calls, [])

    def test_unknown_outcome_survives_restart_and_reuses_exact_request_after_expiry(self):
        card = self.checkout.offer(self.owner, quote())
        self.client.fail = True
        self.assertEqual(self.checkout.confirm(self.owner, card['reviewId'])['state'], 'submitted')
        with self.checkout.db() as db:
            row = self.checkout.latest(self.owner)
            q = json.loads(row['quote'])
            q['expiresAt'] = (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()
            db.execute('UPDATE approvals SET quote=? WHERE id=?', (json.dumps(q), card['reviewId']))
        restarted = self.controller()
        self.assertTrue(restarted.can_restore(self.cookie))
        self.assertFalse(self.controller('http://localhost:5174/mcp').can_restore(self.cookie))
        with self.assertRaises(DemoError):
            restarted.discard(self.owner)
        with self.assertRaises(DemoError):
            restarted.offer(self.owner, quote())
        self.client.fail = False
        self.assertEqual(restarted.confirm(self.owner, card['reviewId'])['state'], 'done')
        self.assertEqual(self.client.calls[0], self.client.calls[1])

    def test_concurrent_confirmations_share_one_authorization(self):
        card = self.checkout.offer(self.owner, quote())
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(lambda _: self.controller().confirm(self.owner, card['reviewId']), range(2)))
        self.assertTrue(all(r['state'] == 'done' for r in results))
        self.assertEqual(len({json.dumps(c, sort_keys=True) for c in self.client.calls}), 1)

    def test_identity_change_and_invalid_secret_fail_before_mutation(self):
        card = self.checkout.offer(self.owner, quote())
        self.client.customer = 'customer-b'
        with self.assertRaisesRegex(DemoError, 'cliente del servidor cambió'):
            self.checkout.confirm(self.owner, card['reviewId'])
        self.assertEqual(self.client.calls, [])
        with self.assertRaises(DemoError):
            Checkout(self.client, 'customer-a', 'local', '', self.path)

    def test_known_rejection_is_safe_and_requires_new_review(self):
        card = self.checkout.offer(self.owner, quote())
        self.client.error = 'QUOTE_CHANGED'
        result = self.checkout.confirm(self.owner, card['reviewId'])
        self.assertEqual(result['state'], 'rejected')
        self.assertIn('Cambió el precio', result['error'])
        self.assertNotIn('private-detail', json.dumps(result))
        with self.assertRaises(DemoError):
            self.checkout.confirm(self.owner, card['reviewId'])

    def test_error_during_recovery_cannot_disprove_an_earlier_commit(self):
        card = self.checkout.offer(self.owner, quote())
        self.client.fail = True
        self.checkout.confirm(self.owner, card['reviewId'])
        self.client.fail = False
        self.client.error = 'CONFIRMATION_REQUIRED'
        result = self.checkout.confirm(self.owner, card['reviewId'])
        self.assertEqual(result['state'], 'submitted')
        self.assertTrue(self.checkout.unresolved(self.owner))
        self.assertEqual(self.client.calls[0], self.client.calls[1])
        with self.assertRaises(DemoError):
            self.checkout.offer(self.owner, quote())

    def test_untrusted_quotes_with_wrong_customer_or_corrupted_totals_are_rejected(self):
        for field, value in [('customerId', 'customer-b'), ('totalMinor', 1), ('items', [None]),
                             ('totalMinor', True), ('expiresAt', '2026-11-23T12:00:00')]:
            q = quote()
            q[field] = value
            with self.subTest(field=field), self.assertRaises((ValueError, TypeError, KeyError)):
                valid_quote(q, 'customer-a')
