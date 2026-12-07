"""User login through a signed synthetic OIDC provider and the actual gas MCP pack."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from dataclasses import replace
import gc
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import warnings
from unittest.mock import Mock
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from starlette.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from auth import AuthenticationError
from browser_oauth import BrowserConfig, BrowserOAuth, UserCredentials
from browser_login import BrowserSite, FLOW_COOKIE, LOGIN_COOKIE, BROWSER_COOKIE
from client import connect, read_profile, DemoError
from test_client import ScriptedModel

ORIGIN = 'http://localhost:8080'
NAVIGATION = {'sec-fetch-site': 'cross-site', 'sec-fetch-mode': 'navigate', 'sec-fetch-dest': 'document'}


class LoginFailureTests(unittest.TestCase):
    def test_profile_diagnostics_allowlist_codes_without_echoing_server_data(self):
        for code, expected in [('IDENTITY_NOT_LINKED', 'IDENTITY_NOT_LINKED'),
                               ('IDENTITY_MODE_MISMATCH', 'IDENTITY_MODE_MISMATCH'),
                               ('private-unrecognized-code', 'TOOL_OR_TRANSPORT_ERROR')]:
            with self.subTest(code=code):
                client = Mock()
                client.call_tool_sync.return_value = {'status': 'error',
                    'structuredContent': {'code': code, 'message': 'private-provider-details'},
                    'content': [{'text': 'Bearer private-token'}]}
                categories = []
                with self.assertRaises(DemoError):
                    read_profile(client, diagnostic=categories.append)
                self.assertEqual(categories, ['PROFILE_ERROR/' + expected])

    def test_failed_redirect_lands_on_public_page_without_exposing_internal_error(self):
        config = BrowserConfig('https://issuer.test/pool', 'https://login.test', 'browser-app',
                               'http://localhost:5180/mcp', 'http://localhost:5180/mcp/invoke', ORIGIN)
        oauth = Mock()
        factory = Mock(side_effect=RuntimeError('private-token-and-backend-details'))
        site = BrowserSite(config, Mock(), oauth=oauth, bundle_factory=factory, trace=True)
        self.addCleanup(site.close)
        browser = self.enterContext(TestClient(site.app(8080), base_url=ORIGIN, follow_redirects=False))
        login = browser.get('/auth/login')
        state = parse_qs(urlsplit(login.headers['location']).query)['state'][0]
        output = io.StringIO()
        with redirect_stdout(output):
            response = browser.get('/auth/callback', params={'state': state, 'code': 'private-code'},
                                   headers=NAVIGATION, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.url.path, '/')
        self.assertEqual(response.url.query, b'login=failed')
        self.assertEqual(output.getvalue(), '[Login] TOKENS_VERIFIED\n[Login] MCP_SESSION_SETUP_FAILED\n')
        self.assertNotIn('private-', response.text + output.getvalue())
        self.assertEqual(browser.get('/api/session').status_code, 401)
        self.assertNotIn(LOGIN_COOKIE, browser.cookies)
        oauth.exchange.return_value.close.assert_called_once()
        # The OAuth return exception is only for public top-level navigation.
        for path, headers in [('/api/session', NAVIGATION), ('/auth/session', NAVIGATION),
                              ('/', {**NAVIGATION, 'sec-fetch-mode': 'cors'}),
                              ('/', {**NAVIGATION, 'sec-fetch-dest': 'iframe'}),
                              ('/', {**NAVIGATION, 'origin': 'https://issuer.test'})]:
            with self.subTest(path=path, headers=headers):
                self.assertEqual(browser.get(path, headers=headers).status_code, 403)
        self.assertEqual(browser.post('/', headers=NAVIGATION).status_code, 403)

    def test_http_500_initialization_reports_status_and_closes_without_coroutine_warning(self):
        class FailedMCP(BaseHTTPRequestHandler):
            def do_POST(self):
                self.rfile.read(int(self.headers.get('Content-Length', '0')))
                self.send_response(500)
                self.end_headers()
                self.wfile.write(b'private-response-body')

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(('127.0.0.1', 0), FailedMCP)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            categories = []
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter('always', RuntimeWarning)
                for _ in range(2):
                    client = connect(f'http://127.0.0.1:{server.server_port}/mcp',
                                     auth_config=None, diagnostic=categories.append)
                    with self.assertLogs('strands', level='ERROR'), self.assertRaises(Exception):
                        client.start()
                    self.assertIsNone(client._background_thread)
                    self.assertIsNone(client._background_thread_event_loop)
                gc.collect()
            self.assertGreaterEqual(len(categories), 2)  # SDK may probe before legacy initialization.
            self.assertEqual(set(categories), {'MCP_HTTP_500'})
            self.assertEqual([str(w.message) for w in caught if issubclass(w.category, RuntimeWarning)], [])
        finally:
            server.shutdown()
            thread.join()
            server.server_close()


class TokenValidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cls.jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(cls.key.public_key()))
        cls.jwk.update(kid='trusted', use='sig', alg='RS256')

    def setUp(self):
        self.config = BrowserConfig('https://issuer.test/pool', 'https://login.test', 'browser-app',
                                    'http://localhost:5180/mcp', 'http://localhost:5180/mcp/invoke', ORIGIN)
        self.config.validate(self.config.resource, 8080)
        self.payload = {'access_token': self.token(), 'id_token': self.token(identity=True),
                        'refresh_token': 'refresh-secret', 'token_type': 'Bearer'}
        self.http = httpx.Client(transport=httpx.MockTransport(self.respond))
        self.oauth = BrowserOAuth(self.config, self.http)
        self.addCleanup(self.oauth.close)

    def token(self, identity=False, **claims):
        now = int(time.time())
        body = {'iss': self.config.issuer, 'sub': 'user-ana', 'iat': now, 'exp': now + 600,
                'aud': 'browser-app' if identity else self.config.resource,
                'token_use': 'id' if identity else 'access', 'nonce': 'expected',
                'client_id': 'browser-app', 'scope': self.config.scope}
        return jwt.encode({**body, **claims}, self.key, algorithm='RS256', headers={'kid': 'trusted'})

    def respond(self, request):
        if request.url.path.endswith('/jwks.json'):
            return httpx.Response(200, json={'keys': [self.jwk]})
        return httpx.Response(200, json=self.payload)

    def test_signed_claims_nonce_audience_type_and_subject_are_required(self):
        self.assertEqual(self.oauth.tokens({}, nonce='expected')[3], 'user-ana')
        original = self.payload.copy()
        for field, token in [
            ('access_token', self.token(aud='https://other.test/mcp')),
            ('access_token', self.token(client_id='other-client')),
            ('access_token', self.token(iss='https://other.test')),
            ('access_token', self.token(scope='other/scope')),
            ('access_token', self.token(exp=int(time.time()) - 10)),
            ('access_token', self.token(identity=True)),
            ('id_token', self.token(identity=True, nonce='wrong')),
            ('id_token', self.token(identity=True, sub='other-user')),
            ('id_token', self.token(identity=True, aud=self.config.resource)),
            ('access_token', jwt.encode({'sub': 'user-ana'}, 'forged-key-only-for-negative-test', algorithm='HS256')),
        ]:
            with self.subTest(field=field, token=token[:8]):
                self.payload = {**original, field: token}
                with self.assertRaises(AuthenticationError) as error:
                    self.oauth.tokens({}, nonce='expected')
                self.assertNotIn(token, str(error.exception))

    def test_refresh_cannot_switch_subject_and_never_replays_a_request(self):
        credentials = UserCredentials(self.oauth, 'old', 'refresh-secret', 0, 'user-ana')
        self.payload['access_token'] = self.token(sub='user-comercio')
        self.payload['id_token'] = self.token(identity=True, sub='user-comercio')
        with self.assertRaises(AuthenticationError):
            credentials.access_token()
        self.assertTrue(credentials.closed)
        self.assertIsNone(credentials._refresh)

    def test_configuration_is_fixed_to_loopback_and_no_untrusted_redirects(self):
        for config in [replace(self.config, domain='https://login.test/extra'),
                       replace(self.config, origin='https://evil.test'),
                       replace(self.config, scope='other/invoke'),
                       replace(self.config, domain='http://login.test'),
                       replace(self.config, issuer='https://user:password@issuer.test/pool')]:
            with self.subTest(config=config), self.assertRaises(ValueError):
                config.validate(self.config.resource, 8080)
        url = self.config.authorization_url('state', 'nonce', 'v' * 43)
        params = parse_qs(urlsplit(url).query)
        self.assertEqual(params['code_challenge_method'], ['S256'])
        self.assertEqual(params['resource'], [self.config.resource])
        self.assertNotIn('v'*43, url)


@unittest.skipUnless(os.environ.get('GAS_LOGIN_TEST_URL'), 'Run npm run test:login')
class BrowserLoginTests(unittest.TestCase):
    def setUp(self):
        self.directory = self.enterContext(tempfile.TemporaryDirectory())
        resource = os.environ['GAS_LOGIN_TEST_URL']
        self.config = BrowserConfig(os.environ['GAS_LOGIN_ISSUER'], os.environ['GAS_LOGIN_DOMAIN'],
                                    'browser-app', resource, resource+'/invoke', ORIGIN, True)
        self.models = []
        self.factory = Mock(side_effect=lambda: self.models.pop(0))
        self.site = self.new_site()
        self.a = self.enterContext(TestClient(self.site.app(8080), base_url=ORIGIN, follow_redirects=False))
        self.b = self.enterContext(TestClient(self.site.app(8080), base_url=ORIGIN, follow_redirects=False))
        self.provider = self.enterContext(httpx.Client(trust_env=False, follow_redirects=False, timeout=10))

    def new_site(self, config=None, port=8080):
        site = BrowserSite(config or self.config, self.factory, checkout=True, tracking=True,
                           secret=os.environ['CHECKOUT_SECRET'], journal=Path(self.directory)/'approvals.sqlite3', port=port)
        self.addCleanup(site.close)
        return site

    def begin(self, browser, user='ana'):
        response = browser.get('/auth/login')
        self.assertEqual(response.status_code, 302)
        url = response.headers['location']
        form = self.provider.get(url)
        choice = re.search(r'href="([^"]+user='+user+r')"', form.text).group(1)
        redirect = self.provider.get(self.config.domain + choice)
        return redirect.headers['location']

    def finish(self, browser, callback):
        response = browser.get(callback, headers=NAVIGATION)
        self.assertEqual(response.status_code, 303)
        # Chrome retains cross-site provenance across callback -> landing redirect.
        landing = browser.get(response.headers['location'], headers=NAVIGATION)
        self.assertEqual(landing.status_code, 200, landing.text)
        return response

    def login(self, browser, user='ana'):
        response = self.finish(browser, self.begin(browser, user))
        self.assertEqual(response.headers['location'], '/', response.headers)
        session = browser.get('/api/session')
        self.assertEqual(session.status_code, 200, session.text)
        browser.headers.update({'origin': ORIGIN, 'x-demo-csrf': session.json()['csrf']})
        return session.json()

    def test_anonymous_state_replay_pkce_and_unbound_identity(self):
        self.assertEqual(self.a.get('/').status_code, 200)
        self.assertEqual(self.a.get('/api/session').status_code, 401)
        self.assertEqual(self.a.get('/chat').headers['location'], '/')
        self.assertEqual(self.a.post('/api/chat', headers={'origin':ORIGIN}, json={'message':'Hola'}).status_code, 401)
        self.assertEqual(self.a.get('/api/session', headers={'sec-fetch-site':'cross-site'}).status_code, 403)
        callback = self.begin(self.a)
        # A callback in a different browser cannot log that browser in.
        self.assertIn('failed', self.finish(self.b, callback).headers['location'])
        self.assertEqual(self.finish(self.a, callback).headers['location'], '/')
        self.assertIn('failed', self.finish(self.a, callback).headers['location'])
        self.factory.assert_not_called()
        callback = self.begin(self.b)
        flow = self.b.cookies.get(FLOW_COOKIE)
        self.site.pending[flow].verifier = 'wrong' * 10
        self.assertIn('failed', self.finish(self.b, callback).headers['location'])
        self.assertEqual(self.b.get('/api/session').status_code, 401)
        callback = self.begin(self.b, 'unbound')
        self.site.bundle_options['options']['trace'] = True
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertIn('failed', self.finish(self.b, callback).headers['location'])
        trace = output.getvalue()
        self.assertIn('[Login] PREFLIGHT_PROFILE\n[Login] PROFILE_ERROR/IDENTITY_NOT_LINKED\n', trace)
        self.assertIn('[Login] MCP_PREFLIGHT_FAILED\n', trace)
        self.assertNotIn('PREFLIGHT_READY', trace)
        self.assertNotIn('user-unbound', trace)
        self.assertNotIn('Bearer ', trace)
        self.assertEqual(self.b.get('/api/session').status_code, 401)

    def test_two_users_checkout_tracking_refresh_logout_and_restart_recovery(self):
        a, b = self.login(self.a), self.login(self.b, 'comercio')
        self.assertEqual(a['customer']['displayName'], 'Ana Demo')
        self.assertEqual(b['customer']['displayName'], 'Comercio Demo')
        self.assertNotEqual(a['csrf'], b['csrf'])
        self.factory.assert_not_called()
        for browser in (self.a, self.b):
            self.assertNotIn('access_token', browser.get('/api/session').text)
            self.assertEqual(browser.post('/api/chat', json={'message':'Hola','customer_id':'customer-a'}).status_code, 400)
        self.models.extend([
            ScriptedModel([('quote_order', {'address_id':'address-a','items':[{'sku':'EX-ACERO-13','quantity':1}]}), 'Cotizado.']),
            ScriptedModel([('quote_order', {'address_id':'address-b','items':[{'sku':'EX-ACERO-13','quantity':1}]}), 'Cotizado.'])])
        reviews = {}
        for browser, customer in [(self.a,'a'), (self.b,'b')]:
            reply = browser.post('/api/chat', json={'message':'Cotiza una garrafa para mi dirección.'})
            self.assertEqual(reply.status_code, 200, reply.text)
            reviews[customer] = reply.json()['checkout']['reviewId']
        self.assertEqual(self.b.post('/api/checkout/confirm', json={'reviewId':reviews['a']}).status_code, 409)
        receipts = {}
        for browser, customer in [(self.a,'a'), (self.b,'b')]:
            confirmation = browser.post('/api/checkout/confirm', json={'reviewId':reviews[customer]})
            self.assertEqual(confirmation.status_code, 200, confirmation.text)
            receipts[customer] = confirmation.json()['checkout']['receipt']
            replay = browser.post('/api/checkout/confirm', json={'reviewId':reviews[customer]})
            self.assertEqual(replay.json()['checkout']['receipt'], receipts[customer])
            own = browser.post('/api/tracking', json={'reference':receipts[customer]['trackingNumber']})
            self.assertEqual(own.status_code, 200, own.text)
        for browser, other in [(self.a,'b'), (self.b,'a')]:
            bundle = self.site.sessions[browser.cookies.get(LOGIN_COOKIE)]
            bundle.session.last_tracking = float('-inf')
            denied = browser.post('/api/tracking', json={'reference':receipts[other]['id']})
            self.assertEqual(denied.status_code, 422, denied.text)
            self.assertNotIn('coordinates', denied.text)
        # All connections for a login share one refresh, while the other user's state stays separate.
        credentials = self.site.sessions[self.a.cookies.get(LOGIN_COOKIE)].credentials
        old_refresh = credentials._refresh
        credentials._expiry = 0
        with ThreadPoolExecutor(3) as pool:
            tokens = list(pool.map(lambda _: credentials.access_token(), range(3)))
        self.assertEqual(len(set(tokens)), 1)
        self.assertNotEqual(old_refresh, credentials._refresh)
        self.assertEqual(credentials.subject, 'user-ana')
        stale = self.a.cookies.get(LOGIN_COOKIE)
        self.assertEqual(self.a.post('/auth/logout', headers={'x-demo-csrf':'wrong'}).status_code, 403)
        self.assertEqual(self.a.post('/auth/logout').status_code, 200)
        self.assertEqual(self.a.get('/api/session').status_code, 401)
        self.assertEqual(self.b.get('/api/session').json()['customer']['displayName'], 'Comercio Demo')
        self.a.cookies.set(LOGIN_COOKIE, stale, domain='localhost.local', path='/')
        self.assertEqual(self.a.get('/api/session').status_code, 401)
        self.a.cookies.delete(LOGIN_COOKIE)
        # A new backend does not authenticate an old cookie, but fresh login recovers its own journal.
        other_site = self.new_site()
        restarted = self.enterContext(TestClient(other_site.app(8080), base_url=ORIGIN, follow_redirects=False))
        restarted.cookies.set(BROWSER_COOKIE, self.a.cookies.get(BROWSER_COOKIE))
        self.assertEqual(restarted.get('/api/session').status_code, 401)
        restored = self.login(restarted)
        self.assertEqual(restored['checkout']['receipt']['id'], receipts['a']['id'])
        self.assertEqual(restored['messages'], [])

    def test_expired_session_and_invalid_refresh_never_fall_back_to_machine(self):
        self.login(self.a)
        bundle = self.site.sessions[self.a.cookies.get(LOGIN_COOKIE)]
        bundle.credentials._refresh = 'invalid-refresh'
        bundle.credentials._expiry = 0
        self.assertEqual(self.a.get('/api/session').status_code, 401)
        self.assertEqual(self.a.post('/api/chat', json={'message':'Hola'}).status_code, 401)
        self.factory.assert_not_called()
        self.b.headers.clear()
        self.login(self.b, 'comercio')
        self.site.sessions[self.b.cookies.get(LOGIN_COOKIE)].created -= 1801
        self.assertEqual(self.b.get('/api/session').status_code, 401)

    @unittest.skipUnless(os.environ.get('GAS_LOGIN_BROWSER') == '1', 'Run npm run test:login:browser')
    def test_browser(self):
        import uvicorn
        sock = socket.socket(); sock.bind(('127.0.0.1', 0)); sock.listen(128)
        port = sock.getsockname()[1]
        config = replace(self.config, origin=f'http://localhost:{port}')
        site = self.new_site(config, port)
        server = uvicorn.Server(uvicorn.Config(site.app(port), access_log=False, log_level='critical', proxy_headers=False))
        thread = threading.Thread(target=server.run, kwargs={'sockets':[sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(100):
                if server.started: break
                time.sleep(.05)
            self.assertTrue(server.started)
            subprocess.run([shutil.which('node'), 'tests/login.browser.mjs'], check=True, timeout=110,
                           env={**os.environ, 'GAS_WEB_TEST_URL':config.origin})
        finally:
            server.should_exit = True
            thread.join(10)
            sock.close()
