"""Website requests exercise real Strands/MCP tools with scripted models, never paid inference."""

from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import threading
import time
import unittest
from unittest.mock import Mock, patch

from starlette.testclient import TestClient
import uvicorn

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from client import connect, preflight
from test_client import ScriptedModel
import web

ORIGIN = 'http://localhost:8080'


class WebTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mcp = connect(os.environ['GAS_AGENT_TEST_URL'])
        cls.mcp.__enter__()
        cls.context = preflight(cls.mcp)

    @classmethod
    def tearDownClass(cls):
        cls.mcp.__exit__(None, None, None)

    def application(self, factory=None, **kwargs):
        factory = factory or Mock(side_effect=lambda: ScriptedModel(['Hola.']))
        return web.create_app(self.mcp, self.context, factory, **kwargs), factory

    def browser(self, app):
        client = self.enterContext(TestClient(app, base_url=ORIGIN))
        response = client.get('/api/session')
        self.assertEqual(response.status_code, 200)
        client.headers.update({'origin': ORIGIN, 'x-demo-csrf': response.json()['csrf']})
        return client

    def test_opening_landing_and_widget_does_not_construct_or_invoke_model(self):
        app, factory = self.application()
        browser = self.browser(app)
        for path in ['/', '/chat', '/assets/chat.js', '/assets/site.css', '/assets/landing.js']:
            response = browser.get(path)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.headers['cache-control'], 'no-store')
            self.assertIn("frame-ancestors 'self'", response.headers['content-security-policy'])
        data = browser.get('/api/session').json()
        self.assertEqual(data['customer']['customerNumber'], 'CLI-DEMO-0001')
        self.assertEqual(data['messages'], [])
        self.assertNotIn('customerId', data['customer'])
        self.assertFalse(data['paidInference'])
        cookie = browser.get('/api/session').headers['set-cookie']
        self.assertIn('HttpOnly', cookie)
        self.assertIn('SameSite=strict', cookie)
        factory.assert_not_called()

    def test_history_uses_real_mcp_and_preserves_all_seven_orders(self):
        model = ScriptedModel([('list_my_orders', {'limit': 5}), 'Solo hay cinco pedidos.'])
        app, _ = self.application(lambda: model, provider='bedrock')
        browser = self.browser(app)
        self.assertTrue(browser.get('/api/session').json()['paidInference'])
        reply = browser.post('/api/chat', json={'message': 'Muéstrame todos mis pedidos.'})
        self.assertEqual(reply.status_code, 200)
        text = reply.json()['reply']
        self.assertIn('7 pedidos', text)
        self.assertIn('ORD-DEMO-0001', text)
        self.assertIn('UYU 1.100,00', text)
        self.assertIn('07:00 (Montevideo)', text)
        self.assertNotIn('Solo hay cinco', text)
        self.assertEqual(browser.get('/api/session').json()['messages'][-1]['text'], text)

    def test_two_browser_sessions_and_reset_do_not_share_model_history(self):
        models = []

        def factory():
            model = ScriptedModel(['Respuesta ficticia.', 'Otra respuesta ficticia.'])
            models.append(model)
            return model

        app, _ = self.application(factory)
        a, b = self.browser(app), self.browser(app)
        self.assertNotEqual(a.cookies.get(web.COOKIE), b.cookies.get(web.COOKIE))
        self.assertEqual(a.post('/api/chat', json={'message': 'private-session-A'}).status_code, 200)
        self.assertEqual(b.post('/api/chat', json={'message': 'session-B'}).status_code, 200)
        self.assertNotIn('private-session-A', json.dumps(models[1].requests))
        self.assertEqual(len(b.get('/api/session').json()['messages']), 2)
        self.assertEqual(a.post('/api/reset', json={}).status_code, 200)
        self.assertEqual(a.get('/api/session').json()['messages'], [])
        a.post('/api/chat', json={'message': 'new-session-A'})
        self.assertNotIn('private-session-A', json.dumps(models[2].requests))
        self.assertEqual(len(b.get('/api/session').json()['messages']), 2)

    def test_foreign_record_and_customer_arguments_cannot_change_identity(self):
        model = ScriptedModel([('get_order', {'order_id': 'ORD-DEMO-0024'}), 'Pedido ajeno: entregado.'])
        app, _ = self.application(lambda: model)
        browser = self.browser(app)
        rejected = browser.post('/api/chat', json={'message': 'Hola', 'customer_id': 'customer-b'})
        self.assertEqual(rejected.status_code, 400)
        self.assertEqual(model.requests, [])
        reply = browser.post('/api/chat', json={'message': 'Dime el pedido ORD-DEMO-0024.'})
        self.assertEqual(reply.status_code, 200)
        self.assertIn('No se encontró', reply.json()['reply'])
        self.assertNotIn('Pedido ajeno', reply.json()['reply'])

    def test_origin_host_csrf_body_and_question_guards_run_before_model(self):
        app, factory = self.application()
        browser = self.browser(app)
        for headers in [{'origin': 'https://untrusted.example'}, {'origin': 'null'},
                        {'host': 'untrusted.example:8080'}, {'sec-fetch-site': 'cross-site'},
                        {'x-demo-csrf': 'incorrect'}]:
            self.assertEqual(browser.post('/api/chat', json={'message': 'Hola'}, headers=headers).status_code, 403)
        browser.headers.pop('origin')
        self.assertEqual(browser.post('/api/chat', json={'message': 'Hola'}).status_code, 403)
        browser.headers['origin'] = ORIGIN
        for message in ['', ' ' * 3, 'a' * 2001, 1, None, ['Hola']]:
            self.assertEqual(browser.post('/api/chat', json={'message': message}).status_code, 400)
        self.assertEqual(browser.post('/api/chat', content='no-json', headers={'content-type': 'application/json'}).status_code, 400)
        self.assertEqual(browser.post('/api/chat', content='x' * 9000,
                                      headers={'content-type': 'application/json'}).status_code, 413)
        self.assertEqual(browser.post('/api/chat', content='hello').status_code, 415)
        self.assertEqual(browser.get('/assets/../../web.py').status_code, 404)
        factory.assert_not_called()

    def test_expired_and_unknown_sessions_do_not_run_inference(self):
        clock = Mock(return_value=0)
        store = web.SessionStore(clock)
        app, factory = self.application(store=store)
        browser = self.browser(app)
        clock.return_value = web.SESSION_SECONDS + 1
        self.assertEqual(browser.post('/api/chat', json={'message': 'Hola'}).status_code, 401)
        self.assertEqual(store.sessions, {})
        factory.assert_not_called()
        for _ in range(web.MAX_SESSIONS):
            store.get(None, create=True)
        self.assertEqual(browser.get('/api/session').status_code, 429)

    def test_same_session_serializes_chat_and_rejects_reset_during_execution(self):
        started, finish = threading.Event(), threading.Event()

        class WaitingConversation:
            def __init__(self, *args, **kwargs):
                pass

            def ask(self, question):
                started.set()
                if not finish.wait(5):
                    raise AssertionError('Test did not release request')
                return 'Terminado.'

        app, _ = self.application()
        browser = self.browser(app)
        with patch('web.Conversation', WaitingConversation), ThreadPoolExecutor(max_workers=1) as pool:
            pending = pool.submit(browser.post, '/api/chat', json={'message': 'Hola'})
            try:
                self.assertTrue(started.wait(3))
                self.assertEqual(browser.post('/api/chat', json={'message': 'Otra'}).status_code, 409)
                self.assertEqual(browser.post('/api/reset', json={}).status_code, 409)
            finally:
                finish.set()
            self.assertEqual(pending.result().status_code, 200)

    def test_provider_failure_is_redacted_and_next_question_can_run(self):
        factory = Mock(side_effect=[RuntimeError('private-token-provider-payload'), ScriptedModel(['Hola.'])])
        app, _ = self.application(factory)
        browser = self.browser(app)
        failed = browser.post('/api/chat', json={'message': 'Hola'})
        self.assertEqual(failed.status_code, 502)
        self.assertNotIn('private-token', failed.text)
        self.assertEqual(browser.post('/api/chat', json={'message': 'Hola otra vez'}).status_code, 200)

    def test_ui_followup_and_customer_existence_claims_use_verified_or_controlled_replies(self):
        model = ScriptedModel([
            ('list_my_orders', {}), 'Historial.', 'Ninguno está en curso.',
            'Sí, Luis Demo está registrado.'
        ])
        app, _ = self.application(lambda: model)
        browser = self.browser(app)
        browser.post('/api/chat', json={'message': 'Todos mis pedidos.'})
        active = browser.post('/api/chat', json={'message': '¿Tengo algún pedido en curso?'}).json()['reply']
        self.assertIn('Pedidos en curso verificados: 1', active)
        self.assertNotIn('Ninguno', active)
        refusal = browser.post('/api/chat', json={'message': '¿Luis Demo está registrado?'}).json()['reply']
        self.assertIn('No puedo confirmar ni descartar', refusal)
        transcript = browser.get('/api/session').json()['messages']
        self.assertFalse(any('Sí, Luis' in message['text'] for message in transcript if message['role'] == 'assistant'))

    @unittest.skipUnless(os.environ.get('GAS_AGENT_BROWSER_TEST') == '1', 'Enable with npm run test:web')
    def test_browser_widget_history_reset_and_mobile_layout(self):
        def factory():
            return ScriptedModel([
                ('list_my_orders', {'limit': 5}), 'Solo hay cinco pedidos.',
                '<img src=x onerror="window.injected=true"> texto literal'
            ])

        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            sock.listen()
            port = sock.getsockname()[1]
            app, _ = self.application(factory, port=port)
            server = uvicorn.Server(uvicorn.Config(app, access_log=False, log_level='critical', proxy_headers=False))
            thread = threading.Thread(target=server.run, kwargs={'sockets': [sock]}, daemon=True)
            thread.start()
            try:
                for _ in range(100):
                    if server.started:
                        break
                    time.sleep(0.05)
                self.assertTrue(server.started)
                subprocess.run([shutil.which('node'), 'tests/web.browser.mjs'], check=True, timeout=90,
                               env={**os.environ, 'GAS_WEB_TEST_URL': f'http://127.0.0.1:{port}'})
            finally:
                server.should_exit = True
                thread.join(10)
                self.assertFalse(thread.is_alive())
