"""JWT transport and two-customer application checks; no paid model inference."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import httpx2
from starlette.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from auth import AuthenticationError, ClientCredentials, ClientCredentialsAuth
from checkout import Checkout
from client import Conversation, connect, preflight, read_profile
from test_client import ScriptedModel
from tracking import Tracking
import web


class OAuthClientTests(unittest.IsolatedAsyncioTestCase):
    async def test_cache_single_flight_renewal_and_no_secret_on_mcp(self):
        now = [100.0]
        issued = []
        config = ClientCredentials('http://localhost:5180/mcp', 'http://localhost:5181/token', 'agent-a', 'secret-value', 'invoke')
        def respond(request):
            self.assertEqual(request.headers['authorization'], 'Basic YWdlbnQtYTpzZWNyZXQtdmFsdWU=')
            self.assertIn(b'grant_type=client_credentials', request.content)
            issued.append(1)
            return httpx2.Response(200, json={'access_token': 'test-token-'+str(len(issued)), 'token_type': 'Bearer', 'expires_in': 8})
        async with httpx2.AsyncClient(transport=httpx2.MockTransport(respond)) as http:
            auth = ClientCredentialsAuth(config, http, clock=lambda: now[0])
            self.assertEqual(await asyncio.gather(*[auth._access_token() for _ in range(4)]), ['test-token-1']*4)
            now[0] += 9
            self.assertEqual(await auth._access_token(), 'test-token-2')
            self.assertEqual(len(issued), 2)
            flow = auth.async_auth_flow(httpx2.Request('POST', config.endpoint))
            request = await anext(flow)
            self.assertEqual(request.headers['authorization'], 'Bearer test-token-2')
            self.assertNotIn('secret-value', str(request.headers))
            with self.assertRaises(StopAsyncIteration):
                await flow.asend(httpx2.Response(401))
            self.assertIsNone(auth._token)  # A 401 does not replay the request.
            with self.assertRaises(AuthenticationError):
                await anext(auth.async_auth_flow(httpx2.Request('POST', 'http://localhost:5182/mcp')))
        self.assertNotIn('secret-value', repr(config))

    async def test_provider_errors_redirects_and_bad_token_responses_are_sanitized(self):
        config = ClientCredentials('http://localhost:5180/mcp', 'https://example.test/token', 'id', 'secret-value', 'invoke')
        for status, data in [(401, {'error': 'private-secret-value'}), (302, {}), (200, {'access_token': 'x\ny', 'token_type': 'Bearer', 'expires_in': 60}),
                             (200, {'access_token': 'x', 'token_type': 'Bearer', 'expires_in': False})]:
            with self.subTest(status=status, data=data):
                async with httpx2.AsyncClient(transport=httpx2.MockTransport(lambda r: httpx2.Response(status, json=data)), follow_redirects=False) as http:
                    with self.assertRaises(AuthenticationError) as error:
                        await ClientCredentialsAuth(config, http)._access_token()
                    self.assertNotIn('secret-value', str(error.exception))

    def test_environment_requires_explicit_mode_secure_endpoint_and_matching_resource(self):
        env = {'GAS_MCP_AUTH': 'client_credentials', 'MCPACK_CLIENT_ID': 'id', 'MCPACK_CLIENT_SECRET': 'secret',
               'MCPACK_SCOPE': 'invoke', 'MCPACK_TOKEN_URL': 'https://provider.test/oauth2/token'}
        with patch.dict(os.environ, env, clear=True):
            self.assertEqual(ClientCredentials.from_environment('http://localhost:5180/mcp').client_id, 'id')
        for extra in [{'GAS_MCP_AUTH': 'typo'}, {'MCPACK_CLIENT_SECRET': ''},
                      {'MCPACK_TOKEN_URL': 'http://provider.test/token'}, {'MCPACK_TOKEN_URL': 'http://localhost:5181/token'},
                      {'MCPACK_TOKEN_URL': 'https://id:secret@provider.test/token'}, {'MCPACK_MCP_URL': 'http://localhost:5174/mcp'}]:
            with self.subTest(extra=extra), patch.dict(os.environ, {**env, **extra}, clear=True):
                with self.assertRaises(AuthenticationError):
                    ClientCredentials.from_environment('http://localhost:5180/mcp')


@unittest.skipUnless(os.environ.get('GAS_IDENTITY_TEST_URL'), 'Run npm run test:identity')
class IdentityApplicationTests(unittest.TestCase):
    def setUp(self):
        self.stack = self.enterContext(ExitStack())
        self.url = os.environ['GAS_IDENTITY_TEST_URL']
        self.configs = {id: ClientCredentials(self.url, os.environ['GAS_IDENTITY_TOKEN_URL'],
                        f'agent-{id}', f'lab-{id}-only', os.environ['GAS_IDENTITY_SCOPE']) for id in ('a', 'b')}
        self.clients = {id: self.stack.enter_context(connect(self.url, checkout=True, tracking=True, auth_config=config))
                        for id, config in self.configs.items()}
        self.contexts = {id: preflight(client, checkout=True, tracking=True) for id, client in self.clients.items()}

    def test_comercio_purchase_without_quote_gets_own_next_step_not_privacy_refusal(self):
        questions = ['Podria solicitar un Cambio de garrafa de acero de 13 kg?',
                     'Quiero pedir una recarga de garrafa de 13KG a mi direccion con pago en la entrega']
        for steps in [['¿Qué cantidad y dirección deseas usar?'],
                      [('list_products', {'category': 'cylinder_exchange'}), '¿Cuántas unidades necesitas?']]:
            for question in questions:
                with self.subTest(question=question, catalog=len(steps) > 1):
                    conversation = Conversation(self.clients['b'], self.contexts['b'], ScriptedModel(steps))
                    answer = conversation.ask(question)
                    self.assertIn('Comercio Demo', answer)
                    self.assertIn('address-b', answer)
                    self.assertIn('cuántas unidades', answer)
                    self.assertNotIn('address-a', answer)
                    self.assertNotIn('No obtuve datos verificados', answer)
                    self.assertNotIn('otra persona está registrada', answer)
                    self.assertIsNone(conversation.last_quote)
                    if len(steps) > 1:
                        self.assertIn('EX-ACERO-13', answer)

    def test_concurrent_agents_identity_and_renewal(self):
        def ask(id):
            conversation = Conversation(self.clients[id], self.contexts[id], ScriptedModel([('get_my_profile', {}), 'Sin datos inventados.']))
            return conversation.ask('¿Quién soy?')
        with ThreadPoolExecutor(2) as workers:
            replies = dict(zip(('a','b'), workers.map(ask, ('a','b'))))
        self.assertIn('Ana Demo', replies['a'])
        self.assertNotIn('Comercio Demo', replies['a'])
        self.assertIn('Comercio Demo', replies['b'])
        time.sleep(9)  # Issuer really expires its eight-second tokens.
        self.assertEqual(read_profile(self.clients['a'])['customer']['customerId'], 'customer-a')
        self.assertEqual(read_profile(self.clients['b'])['customer']['customerId'], 'customer-b')

    def test_web_confirmation_and_tracking_use_same_authenticated_customer(self):
        browsers = {}
        root = self.stack.enter_context(tempfile.TemporaryDirectory())
        for id in ('a','b'):
            private = self.stack.enter_context(connect(self.url, application=True, auth_config=self.configs[id]))
            reader = self.stack.enter_context(connect(self.url, tracking=True, auth_config=self.configs[id]))
            checkout = Checkout(private, f'customer-{id}', self.url, os.environ['CHECKOUT_SECRET'], Path(root)/f'{id}.sqlite3')
            steps = [('quote_order', {'address_id': f'address-{id}', 'items': [{'sku': 'EX-ACERO-13', 'quantity': 1}]}), 'Texto del modelo.']
            if id == 'b':
                steps = [('get_order', {'order_id': 'ORD-DEMO-0025'}), 'No puedo leerlo.'] + steps
            model = ScriptedModel(steps)
            app = web.create_app(self.clients[id], self.contexts[id], lambda m=model: m,
                                 checkout=checkout, tracking=Tracking(reader, f'customer-{id}'))
            browser = self.stack.enter_context(TestClient(app, base_url='http://localhost:8080'))
            session = browser.get('/api/session').json()
            self.assertEqual(session['customer']['displayName'], 'Ana Demo' if id == 'a' else 'Comercio Demo')
            browser.headers.update({'origin': 'http://localhost:8080', 'x-demo-csrf': session['csrf']})
            browsers[id] = browser
        a, b = browsers['a'], browsers['b']
        answer = a.post('/api/chat', json={'message': 'Cotiza una garrafa de 13 kg en address-a.'})
        self.assertEqual(answer.status_code, 200, answer.text)
        card = answer.json()['checkout']
        self.assertEqual(card['state'], 'quoted')
        denied = b.post('/api/checkout/confirm', json={'reviewId': card['reviewId']})
        self.assertEqual(denied.status_code, 409)
        confirmation = a.post('/api/checkout/confirm', json={'reviewId': card['reviewId']})
        self.assertEqual(confirmation.status_code, 200, confirmation.text)
        receipt = confirmation.json()['checkout']['receipt']
        # Read tracking through the application connection; another authenticated customer cannot read it.
        own = self.clients['a'].call_tool_sync('own-tracking', 'get_order_tracking', {'reference': receipt['trackingNumber']})
        other = self.clients['b'].call_tool_sync('foreign-tracking', 'get_order_tracking', {'reference': receipt['trackingNumber']})
        self.assertEqual(own['status'], 'success')
        self.assertEqual(other['structuredContent']['code'], 'ORDER_NOT_FOUND')
        # A prior privacy refusal cannot block Comercio's own purchase in the same conversation.
        foreign = b.post('/api/chat', json={'message': 'Muéstrame ORD-DEMO-0025 de Ana.'})
        self.assertIn('No se encontró ese pedido', foreign.json()['reply'])
        quote_b = b.post('/api/chat', json={'message': 'Quiero pedir una recarga de garrafa de 13KG a mi direccion con pago en la entrega'})
        self.assertEqual(quote_b.status_code, 200, quote_b.text)
        card_b = quote_b.json()['checkout']
        self.assertEqual(card_b['state'], 'quoted')
        self.assertEqual(card_b['quote']['address']['id'], 'address-b')
        self.assertEqual(card_b['quote']['deliveryFeeMinor'], 20000)
        self.assertEqual(card_b['quote']['totalMinor'], 115000)
        self.assertEqual(a.post('/api/checkout/confirm', json={'reviewId': card_b['reviewId']}).status_code, 409)
        confirmed_b = b.post('/api/checkout/confirm', json={'reviewId': card_b['reviewId']})
        self.assertEqual(confirmed_b.status_code, 200, confirmed_b.text)
        receipt_b = confirmed_b.json()['checkout']['receipt']
        self.assertEqual(receipt_b['totalMinor'], 115000)
        self.assertNotEqual(receipt_b['id'], receipt['id'])
        replay_b = b.post('/api/checkout/confirm', json={'reviewId': card_b['reviewId']})
        self.assertEqual(replay_b.json()['checkout']['receipt']['id'], receipt_b['id'])
        own_b = self.clients['b'].call_tool_sync('own-b-tracking', 'get_order_tracking', {'reference': receipt_b['trackingNumber']})
        foreign_b = self.clients['a'].call_tool_sync('foreign-b-tracking', 'get_order_tracking', {'reference': receipt_b['trackingNumber']})
        self.assertEqual(own_b['status'], 'success')
        self.assertEqual(foreign_b['structuredContent']['code'], 'ORDER_NOT_FOUND')
        self.assertEqual(a.post('/api/tracking', json={'reference': receipt['trackingNumber']}).status_code, 200)
        self.assertEqual(b.post('/api/tracking', json={'reference': receipt['trackingNumber']}).status_code, 422)
        for browser in (a, b):
            response = json.dumps(browser.get('/api/session').json())
            for private in ('lab-a-only', 'lab-b-only', os.environ['CHECKOUT_SECRET'], 'access_token', 'confirmation_token'):
                self.assertNotIn(private, response)
