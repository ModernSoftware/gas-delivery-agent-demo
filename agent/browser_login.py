"""Local backend-for-frontend: a distinct MCP/agent/checkout bundle per login session."""
from contextlib import ExitStack
from dataclasses import dataclass
import json
import re
import secrets
import threading
import time
from urllib.parse import urlsplit

from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import JSONResponse, RedirectResponse

from auth import AuthenticationError
from browser_oauth import BrowserOAuth, FAILURE
from checkout import Checkout
from client import connect, preflight, read_profile
from tracking import Tracking
from web import create_app, LocalBoundary, Session, MAX_SESSIONS, SESSION_SECONDS

LOGIN_COOKIE = 'gas_login'
FLOW_COOKIE = 'gas_login_flow'
BROWSER_COOKIE = 'gas_checkout_browser'
OPAQUE = re.compile(r'[A-Za-z0-9_-]{43}')


class BoundStore:
    """The outer authenticated cookie selects this store; inner cookies cannot select a user."""
    clock = staticmethod(time.monotonic)

    def __init__(self, session):
        self.session = session

    def get(self, token, create=False):
        return None, self.session


class Bundle:
    def __init__(self, credentials, browser, factory, *, checkout, tracking, secret, journal, port, options):
        self.credentials = credentials
        self.stack = ExitStack()
        self.active = 0
        self.retired = False
        self.created = time.monotonic()
        trace = options.get('trace', False)
        def diagnostic(category):
            if trace:
                print(f'[Login] {category}', flush=True)
        stage = 'MCP_CONNECT'
        try:
            client = self.stack.enter_context(connect(credentials.endpoint, checkout=checkout,
                                                      tracking=tracking, auth_config=credentials, diagnostic=diagnostic))
            stage = 'MCP_PREFLIGHT'
            self.context = preflight(client, checkout=checkout, tracking=tracking, diagnostic=diagnostic)
            self.client = client
            customer = self.context.profile['customer']['customerId']
            # Recovery requires this browser nonce AND a fresh login for the same verified
            # subject/customer. A leftover cookie alone never restores an authenticated session.
            owner_key = json.dumps([browser, credentials.oauth.config.issuer, credentials.subject,
                                    credentials.oauth.config.client_id, customer])
            self.session = Session(time.monotonic(), owner_key)
            self.checkout = None
            reader = None
            if checkout:
                stage = 'CHECKOUT_CONNECT'
                private = self.stack.enter_context(connect(credentials.endpoint, application=True, auth_config=credentials,
                                                           diagnostic=diagnostic))
                self.checkout = Checkout(private, customer, credentials.endpoint, secret, journal)
            if tracking:
                stage = 'TRACKING_CONNECT'
                connection = self.stack.enter_context(connect(credentials.endpoint, tracking=True, auth_config=credentials,
                                                              diagnostic=diagnostic))
                reader = Tracking(connection, customer)
            self.app = create_app(client, self.context, factory, port=port, store=BoundStore(self.session),
                                  checkout=self.checkout, tracking=reader, managed_session=True, **options)
        except Exception:
            diagnostic(stage + '_FAILED')
            self.close()
            raise

    def verify_current_customer(self):
        profile = read_profile(self.client)
        if profile['customer']['customerId'] != self.context.profile['customer']['customerId']:
            raise AuthenticationError(FAILURE)

    def close(self):
        # The caller ensures in-flight requests have left the bundle before closing MCP.
        try:
            self.stack.close()
        finally:
            self.credentials.close()


@dataclass(repr=False)
class Pending:
    state: str
    nonce: str
    verifier: str
    browser: str
    created: float


class BrowserSite:
    def __init__(self, config, model_factory, *, checkout=False, tracking=False, secret=None,
                 journal='local-data/browser-checkout.sqlite3', port=8080, oauth=None, bundle_factory=Bundle, **options):
        self.config = config
        config.validate(config.resource, port)
        self.oauth = oauth or BrowserOAuth(config)
        self.factory = model_factory
        self.bundle_factory = bundle_factory
        self.bundle_options = dict(checkout=checkout, tracking=tracking, secret=secret, journal=journal,
                                   port=port, options=options)
        self.public = create_app(None, None, model_factory, port=port, **options)
        self.lock = threading.Lock()
        self.pending = {}
        self.sessions = {}
        self.starting = 0
        self.gate = threading.BoundedSemaphore(2)

    def close(self):
        for bundle in list(self.sessions.values()):
            bundle.close()
        self.sessions.clear()
        self.pending.clear()
        self.oauth.close()

    def acquire(self, token):
        expired = []
        with self.lock:
            for key, bundle in list(self.sessions.items()):
                if time.monotonic() - bundle.created >= SESSION_SECONDS or bundle.credentials.closed:
                    del self.sessions[key]
                    bundle.retired = True
                    if not bundle.active:
                        expired.append(bundle)
            result = self.sessions.get(token)
            if result:
                result.active += 1
        for bundle in expired:
            bundle.close()
        return result

    def release(self, bundle):
        with self.lock:
            bundle.active -= 1
            close = bundle.retired and bundle.active == 0
        if close:
            bundle.close()

    def retire(self, token):
        with self.lock:
            bundle = self.sessions.pop(token, None)
            if bundle:
                bundle.retired = True
        if bundle:
            bundle.credentials.close()
            if not bundle.active:
                bundle.close()

    def begin(self, request):
        flow, state, nonce, verifier = [secrets.token_urlsafe(32) for _ in range(4)]
        browser = request.cookies.get(BROWSER_COOKIE, '')
        if not OPAQUE.fullmatch(browser):
            browser = secrets.token_urlsafe(32)
        with self.lock:
            self.pending = {key: item for key, item in self.pending.items()
                            if time.monotonic() - item.created < 300}
            if len(self.pending) >= 32:
                return JSONResponse({'error': 'Hay demasiados intentos. Espera unos minutos.'}, status_code=429)
            self.pending[flow] = Pending(state, nonce, verifier, browser, time.monotonic())
        response = RedirectResponse(self.config.authorization_url(state, nonce, verifier), status_code=302)
        response.set_cookie(FLOW_COOKIE, flow, max_age=300, httponly=True, samesite='lax', path='/auth')
        response.set_cookie(BROWSER_COOKIE, browser, max_age=604800, httponly=True, samesite='lax', path='/')
        return response

    def callback(self, request):
        bundle = credentials = None
        reserved = False
        stage = 'CALLBACK_CHECK'
        trace = self.bundle_options['options'].get('trace', False)
        try:
            query = request.query_params
            flow = request.cookies.get(FLOW_COOKIE, '')
            with self.lock:
                pending = self.pending.pop(flow, None)
                if (pending is None or time.monotonic() - pending.created >= 300
                        or len(query.getlist('state')) != 1
                        or not secrets.compare_digest(query.get('state', ''), pending.state)
                        or len(query.getlist('code')) != 1 or 'error' in query
                        or not 1 <= len(query['code']) <= 4096
                        or len(self.sessions) + self.starting >= MAX_SESSIONS):
                    raise AuthenticationError(FAILURE)
                self.starting += 1
                reserved = True
            stage = 'TOKEN_EXCHANGE_OR_VALIDATION'
            credentials = self.oauth.exchange(query['code'], pending.verifier, pending.nonce)
            if trace:
                print('[Login] TOKENS_VERIFIED', flush=True)
            stage = 'MCP_SESSION_SETUP'
            bundle = self.bundle_factory(credentials, pending.browser, self.factory, **self.bundle_options)
            token = secrets.token_urlsafe(32)
            self.retire(request.cookies.get(LOGIN_COOKIE))
            with self.lock:
                self.sessions[token] = bundle
            response = RedirectResponse('/', status_code=303)
            response.set_cookie(LOGIN_COOKIE, token, max_age=SESSION_SECONDS, httponly=True, samesite='lax', path='/')
            response.delete_cookie('gas_demo_session', path='/api')
            if trace:
                print('[Login] SESSION_READY', flush=True)
        except Exception:
            if trace:
                print(f'[Login] {stage}_FAILED', flush=True)
            if bundle:
                bundle.close()
            elif credentials:
                credentials.close()
            response = RedirectResponse('/?login=failed', status_code=303)
        finally:
            if reserved:
                with self.lock:
                    self.starting -= 1
        response.delete_cookie(FLOW_COOKIE, path='/auth')
        return response

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return await self.public(scope, receive, send)
        if len(scope.get('query_string', b'')) > 8192:
            return await JSONResponse({'error': 'La solicitud es demasiado grande.'}, 400)(scope, receive, send)
        request = Request(scope, receive)
        path = request.url.path
        if request.headers.get('host') != urlsplit(self.config.origin).netloc:
            return await JSONResponse({'error': 'Abre la dirección localhost configurada para el login.'}, 403)(scope, receive, send)
        if path == '/auth/login' and request.method == 'GET':
            response = self.begin(request)
            return await response(scope, receive, send)
        if path == '/auth/callback' and request.method == 'GET':
            if not self.gate.acquire(blocking=False):
                return await JSONResponse({'error': 'El login está ocupado. Vuelve a intentar.'}, 429)(scope, receive, send)
            try:
                response = await run_in_threadpool(self.callback, request)
            finally:
                self.gate.release()
            return await response(scope, receive, send)
        if path == '/auth/signed-out' and request.method == 'GET':
            return await RedirectResponse('/', 303)(scope, receive, send)

        token = request.cookies.get(LOGIN_COOKIE)
        bundle = await run_in_threadpool(self.acquire, token)
        try:
            if path == '/auth/session' and request.method == 'GET':
                data = {'loginEnabled': True, 'authenticated': bundle is not None}
                if bundle:
                    data.update(csrf=bundle.session.csrf, customer=bundle.context.profile['customer']['displayName'])
                return await JSONResponse(data)(scope, receive, send)
            if path == '/auth/logout' and request.method == 'POST':
                if not bundle or not secrets.compare_digest(request.headers.get('x-demo-csrf', '').encode(), bundle.session.csrf.encode()):
                    return await JSONResponse({'error': 'Recarga la página antes de cerrar sesión.'}, 403)(scope, receive, send)
                await run_in_threadpool(self.retire, token)
                response = JSONResponse({'redirect': self.config.logout_url})
                response.delete_cookie(LOGIN_COOKIE, path='/')
                return await response(scope, receive, send)
            if path.startswith('/api/') or path in ('/chat', '/tracking'):
                if not bundle:
                    response = (JSONResponse({'error': 'Inicia sesión para acceder a tus pedidos.', 'loginRequired': True}, 401)
                                if path.startswith('/api/') else RedirectResponse('/', 303))
                    return await response(scope, receive, send)
                if not self.gate.acquire(blocking=False):
                    return await JSONResponse({'error': 'El asistente está ocupado. Vuelve a intentar.'}, 429)(scope, receive, send)
                try:
                    await run_in_threadpool(bundle.credentials.access_token)
                    # Check mappings before showing cached customer/session data as well as in tools.
                    if path == '/api/session':
                        await run_in_threadpool(bundle.verify_current_customer)
                except Exception:
                    await run_in_threadpool(self.retire, token)
                    response = JSONResponse({'error': FAILURE, 'loginRequired': True}, 401)
                    return await response(scope, receive, send)
                else:
                    return await bundle.app(scope, receive, send)
                finally:
                    self.gate.release()
            return await self.public(scope, receive, send)
        finally:
            if bundle:
                if bundle.credentials.closed:
                    await run_in_threadpool(self.retire, token)
                await run_in_threadpool(self.release, bundle)

    def app(self, port):
        return LocalBoundary(self, port, callback_paths=('/auth/callback', '/auth/signed-out'))
