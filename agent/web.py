"""Local Spanish website. The browser never receives model credentials or calls MCP directly."""

import argparse
import copy
import json
import logging
import os
from contextlib import ExitStack
from pathlib import Path
import secrets
import sys
import threading
import time

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse
from starlette.routing import Route
import uvicorn

from client import Conversation, DemoError, MAX_MESSAGES, MAX_QUESTION_CHARS, connect, preflight
from main import build_model, timeout_seconds
from checkout import Checkout
from tracking import Tracking

STATIC = Path(__file__).with_name('static')
COOKIE = 'gas_demo_session'
SESSION_SECONDS = 1800
MAX_SESSIONS = 8
MAX_BODY_BYTES = 8192


class Session:
    def __init__(self, now, token):
        self.owner = Checkout.owner(token)
        self.csrf = secrets.token_urlsafe(32)
        self.touched = now
        self.lock = threading.Lock()
        self.conversation = None
        self.transcript = []
        self.last_tracking = float('-inf')


class SessionStore:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.lock = threading.Lock()
        self.sessions = {}
        self.restore = None

    def get(self, token, create=False):
        with self.lock:
            now = self.clock()
            for key, session in list(self.sessions.items()):
                if now - session.touched >= SESSION_SECONDS and not session.lock.locked():
                    del self.sessions[key]

            session = self.sessions.get(token)
            if session is None and create:
                if len(self.sessions) >= MAX_SESSIONS:
                    raise HTTPException(429, 'Hay demasiadas sesiones abiertas. Cierra las otras y espera unos minutos.')
                if not self.restore or not self.restore(token):
                    token = secrets.token_urlsafe(32)
                session = self.sessions[token] = Session(now, token)
            if session is None:
                raise HTTPException(401, 'La sesión venció. Recarga la página para comenzar de nuevo.')

            session.touched = now
            return token, session


class LocalBoundary:
    """Local-only Host/Origin checks plus same-origin, bounded POST requests."""

    def __init__(self, app, port, callback_paths=()):
        self.app = app
        self.hosts = {f'localhost:{port}', f'127.0.0.1:{port}', f'[::1]:{port}'}
        self.callback_paths = callback_paths

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return await self.app(scope, receive, send)

        request = Request(scope)
        host = request.headers.get('host', '')
        origin = request.headers.get('origin')
        bad_origin = origin is not None and origin != 'http://' + host
        # Fetch Metadata keeps cross-site provenance throughout an OAuth redirect
        # chain, including callback -> /. Only public top-level GET navigation is
        # allowed here; API routes, iframes and mutations retain their guards.
        navigation = (request.method == 'GET' and request.url.path in ('/', *self.callback_paths) and origin is None
                    and request.headers.get('sec-fetch-mode') in (None, 'navigate')
                    and request.headers.get('sec-fetch-dest') in (None, 'document'))
        blocked = (host not in self.hosts or bad_origin
                   or (request.headers.get('sec-fetch-site') == 'cross-site' and not navigation)
                   or (request.method == 'POST' and origin != 'http://' + host))

        async def secure_send(message):
            if message['type'] == 'http.response.start':
                message['headers'] = list(message.get('headers', [])) + [
                    (b'cache-control', b'no-store'),
                    (b'x-content-type-options', b'nosniff'),
                    (b'referrer-policy', b'no-referrer'),
                    (b'content-security-policy', b"default-src 'self'; script-src 'self'; style-src 'self'; "
                     b"connect-src 'self'; img-src 'self' data:; frame-src 'self'; frame-ancestors 'self'; "
                     b"base-uri 'none'; form-action 'self'")
                ]
            await send(message)

        if blocked:
            response = JSONResponse({'error': 'Abre esta demostración desde su dirección local.'}, status_code=403)
            return await response(scope, receive, secure_send)

        await self.app(scope, receive, secure_send)


async def body_json(request, expected):
    if request.headers.get('content-type', '').split(';')[0].strip() != 'application/json':
        raise HTTPException(415, 'La solicitud debe usar JSON.')

    raw = bytearray()
    async for chunk in request.stream():
        raw.extend(chunk)
        if len(raw) > MAX_BODY_BYTES:
            raise HTTPException(413, 'La solicitud es demasiado grande.')

    try:
        data = json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        raise HTTPException(400, 'La solicitud no contiene JSON válido.') from None

    if not isinstance(data, dict) or set(data) != expected:
        raise HTTPException(400, 'La solicitud contiene campos no admitidos.')

    return data


def create_app(client, context, model_factory, *, port=8080, provider='ollama', timeout=90, trace=False,
               store=None, checkout=None, tracking=None, managed_session=False):
    store = store or SessionStore()
    store.restore = checkout.can_restore if checkout and not managed_session else None
    slots = threading.BoundedSemaphore(2)

    def authenticated(request):
        _, session = store.get(request.cookies.get(COOKIE))
        supplied = request.headers.get('x-demo-csrf', '')
        if not secrets.compare_digest(supplied.encode('utf8'), session.csrf.encode('utf8')):
            raise HTTPException(403, 'Recarga la página antes de enviar otra consulta.')
        return session

    async def bootstrap(request):
        token, session = store.get(request.cookies.get(COOKIE), create=True)
        if not session.lock.acquire(blocking=False):
            raise HTTPException(409, 'Hay una consulta en curso. Espera y vuelve a intentar.')
        try:
            customer = context.profile['customer']
            response = JSONResponse({
                'customer': {key: customer[key] for key in ['displayName', 'customerNumber']},
                'csrf': session.csrf,
                'messages': copy.deepcopy(session.transcript),
                'maxQuestionChars': MAX_QUESTION_CHARS,
                'maxQuestions': MAX_MESSAGES,
                'paidInference': provider in {'bedrock', 'anthropic'},
                'checkoutEnabled': checkout is not None,
                'trackingEnabled': tracking is not None,
                'checkout': checkout.current(session.owner) if checkout else None
            })
            if not managed_session:
                response.set_cookie(COOKIE, token, max_age=SESSION_SECONDS, httponly=True,
                                    samesite='strict', path='/api')
            return response
        finally:
            session.lock.release()

    def answer(session, question):
        if session.conversation is None:
            session.conversation = Conversation(client, context, model_factory(), trace=trace, timeout=timeout)
        reply = session.conversation.ask(question)
        message = {'role': 'assistant', 'text': reply}
        if checkout and session.conversation.last_quote is not None:
            review = checkout.offer(session.owner, session.conversation.last_quote)
            # Display position only: approval still requires the authenticated checkout route.
            message['reviewId'] = review['reviewId']
        session.transcript.extend([{'role': 'user', 'text': question}, message])
        # Conversation may reset itself after a limit; bound the displayed history too.
        session.transcript = session.transcript[-MAX_MESSAGES * 2:]
        return reply

    async def chat(request):
        session = authenticated(request)
        data = await body_json(request, {'message'})
        question = data['message']
        if not isinstance(question, str) or not 1 <= len(question.strip()) <= MAX_QUESTION_CHARS:
            raise HTTPException(400, f'Escribe una pregunta de 1 a {MAX_QUESTION_CHARS} caracteres.')
        if not session.lock.acquire(blocking=False):
            raise HTTPException(409, 'Ya hay una consulta en curso en esta sesión.')
        if not slots.acquire(blocking=False):
            session.lock.release()
            raise HTTPException(429, 'El asistente está ocupado. Inténtalo de nuevo en unos momentos.')

        try:
            if checkout and checkout.unresolved(session.owner):
                raise DemoError('Recupera primero el resultado de la solicitud confirmada con su botón.')
            reply = await run_in_threadpool(answer, session, question.strip())
            return JSONResponse({'reply': reply, 'checkout': checkout.current(session.owner) if checkout else None})
        except DemoError as error:
            return JSONResponse({'error': str(error).replace('Usa /reiniciar.', 'Pulsa Reiniciar.')}, status_code=422)
        except Exception:
            session.conversation = None
            return JSONResponse({'error': 'El asistente no pudo completar la consulta. '
                                 'La conversación del modelo se reinició. Puedes intentarlo de nuevo.'}, status_code=502)
        finally:
            session.touched = store.clock()
            slots.release()
            session.lock.release()

    async def reset(request):
        session = authenticated(request)
        await body_json(request, set())
        if not session.lock.acquire(blocking=False):
            raise HTTPException(409, 'Espera a que termine la consulta antes de reiniciar.')
        try:
            if checkout:
                checkout.discard(session.owner)
            session.conversation = None
            session.transcript.clear()
            return JSONResponse({'reset': True})
        except DemoError as error:
            return JSONResponse({'error': str(error)}, status_code=409)
        finally:
            session.lock.release()

    async def checkout_action(request):
        session = authenticated(request)
        if checkout is None:
            raise HTTPException(404, 'El checkout no está habilitado.')
        data = await body_json(request, {'reviewId'})
        review_id = data['reviewId']
        if not isinstance(review_id, str) or not 1 <= len(review_id) <= 100:
            raise HTTPException(400, 'La tarjeta no es válida.')
        if not session.lock.acquire(blocking=False):
            raise HTTPException(409, 'Espera a que termine la operación en curso.')
        if not slots.acquire(blocking=False):
            session.lock.release()
            raise HTTPException(429, 'El checkout está ocupado. Inténtalo de nuevo.')
        try:
            operation = checkout.confirm if request.url.path.endswith('/confirm') else checkout.discard
            state = await run_in_threadpool(operation, session.owner, review_id)
            return JSONResponse({'checkout': state})
        except DemoError as error:
            return JSONResponse({'error': str(error), 'checkout': checkout.current(session.owner)}, status_code=409)
        except Exception:
            return JSONResponse({'error': 'No se pudo completar la operación. Recarga la página y recupera la solicitud confirmada antes de iniciar otra compra.'}, status_code=502)
        finally:
            session.touched = store.clock()
            slots.release()
            session.lock.release()

    async def track(request):
        session = authenticated(request)
        if tracking is None:
            raise HTTPException(404, 'El seguimiento no está habilitado. Usa --tracking después del Workshop 10.')
        data = await body_json(request, {'reference'})
        if not session.lock.acquire(blocking=False):
            raise HTTPException(409, 'Hay una consulta en curso. Vuelve a intentar en unos segundos.')
        if not slots.acquire(blocking=False):
            session.lock.release()
            raise HTTPException(429, 'El seguimiento está ocupado. Vuelve a intentar.')
        try:
            now = store.clock()
            if now - session.last_tracking < 1:
                raise HTTPException(429, 'Espera un segundo entre consultas de seguimiento.')
            session.last_tracking = now
            result = await run_in_threadpool(tracking.read, data['reference'])
            return JSONResponse({'tracking': result})
        except DemoError as error:
            return JSONResponse({'error': str(error)}, status_code=422)
        except HTTPException:
            raise
        except Exception:
            return JSONResponse({'error': 'No se pudo actualizar el seguimiento. Se ocultaron las coordenadas anteriores.'}, status_code=502)
        finally:
            slots.release()
            session.lock.release()

    async def public_file(request):
        path = {'/': 'index.html', '/chat': 'chat.html', '/assets/site.css': 'site.css',
                '/assets/chat.js': 'chat.js', '/assets/landing.js': 'landing.js',
                '/tracking': 'tracking.html', '/assets/tracking.js': 'tracking.js',
                '/assets/session.js': 'session.js'}[request.url.path]
        return FileResponse(STATIC / path)

    async def http_error(request, error):
        message = error.detail if isinstance(error.detail, str) else 'No se pudo completar la solicitud.'
        return JSONResponse({'error': message}, status_code=error.status_code)

    routes = [Route(path, public_file) for path in ['/', '/chat', '/assets/site.css',
                                                   '/assets/chat.js', '/assets/landing.js', '/tracking', '/assets/tracking.js',
                                                   '/assets/session.js']]
    routes += [Route('/api/session', bootstrap), Route('/api/chat', chat, methods=['POST']),
               Route('/api/reset', reset, methods=['POST']),
               Route('/api/tracking', track, methods=['POST']),
               Route('/api/checkout/confirm', checkout_action, methods=['POST']),
               Route('/api/checkout/discard', checkout_action, methods=['POST'])]
    app = Starlette(routes=routes, exception_handlers={HTTPException: http_error}, max_body_size=MAX_BODY_BYTES)
    return LocalBoundary(app, port)


def local_port(value):
    try:
        port = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError('Indica un puerto entre 1024 y 65535.') from None
    if not 1024 <= port <= 65535:
        raise argparse.ArgumentTypeError('Indica un puerto entre 1024 y 65535.')
    return port


def main(argv=None):
    parser = argparse.ArgumentParser(description='Gas a Casa — Demo: página y chat locales en español.')
    parser.add_argument('--mcp-url', default='http://localhost:5173/mcp')
    parser.add_argument('--port', type=local_port, default=8080)
    parser.add_argument('--provider', choices=['ollama', 'anthropic', 'bedrock'], required=True)
    parser.add_argument('--model', required=True)
    parser.add_argument('--region')
    parser.add_argument('--ollama-url', default='http://localhost:11434')
    parser.add_argument('--question-timeout', type=timeout_seconds, default=90)
    parser.add_argument('--model-timeout', type=timeout_seconds, default=60)
    parser.add_argument('--trace', action='store_true')
    parser.add_argument('--checkout', action='store_true', help='Habilita cotizaciones y confirmación explícita local.')
    parser.add_argument('--tracking', action='store_true', help='Habilita seguimiento simulado de pedidos propios.')
    parser.add_argument('--checkout-db', default='local-data/web-checkout.sqlite3')
    parser.add_argument('--login-config', help='Configuración pública de login Cognito; Workshop 12.')
    args = parser.parse_args(argv)
    logging.disable(logging.CRITICAL)

    try:
        # Validate provider settings before listening; construction never invokes inference.
        model = build_model(args.provider, args.model, args.region, args.ollama_url,
                            model_timeout=args.model_timeout)
        first_model = [model]
        model_lock = threading.Lock()

        def model_factory():
            with model_lock:
                if first_model:
                    return first_model.pop()
            return build_model(
                args.provider, args.model, args.region, args.ollama_url, model_timeout=args.model_timeout
            )

        with ExitStack() as stack:
            if args.login_config:
                from auth import AuthenticationError
                from browser_oauth import BrowserConfig
                from browser_login import BrowserSite
                import re
                if os.environ.get('GAS_MCP_AUTH', 'none') != 'none':
                    raise DemoError('El login usa credenciales por sesión. Configura GAS_MCP_AUTH=none; consulta Workshop 12.')
                if args.checkout and not re.fullmatch('[a-f0-9]{64}', os.environ.get('CHECKOUT_SECRET', '')):
                    raise DemoError('Configura CHECKOUT_SECRET antes de habilitar --checkout.')
                try:
                    config = BrowserConfig.load(args.login_config, args.mcp_url, args.port)
                except AuthenticationError as error:
                    raise DemoError(str(error)) from None
                site = BrowserSite(config, model_factory, port=args.port, provider=args.provider,
                                   timeout=args.question_timeout, trace=args.trace, checkout=args.checkout,
                                   tracking=args.tracking, secret=os.environ.get('CHECKOUT_SECRET'), journal=args.checkout_db)
                stack.callback(site.close)
                print(f'Gas a Casa — Demo: http://localhost:{args.port}', flush=True)
                print('Inicia sesión para acceder al asistente. Cada sesión usa la identidad verificada de su usuario.')
                print('Datos ficticios. Abrir la página o iniciar sesión no invoca el modelo.')
                if args.provider in {'bedrock', 'anthropic'}:
                    print('Enviar una pregunta usa inferencia de pago.')
                uvicorn.run(site.app(args.port), host='localhost', port=args.port, access_log=False,
                            log_level='critical', proxy_headers=False, timeout_keep_alive=5, limit_concurrency=16)
                return 0
            client = stack.enter_context(connect(args.mcp_url, checkout=args.checkout, tracking=args.tracking))
            context = preflight(client, checkout=args.checkout, tracking=args.tracking)
            checkout = None
            tracking = None
            if args.checkout:
                private = stack.enter_context(connect(args.mcp_url, application=True))
                checkout = Checkout(private, context.profile['customer']['customerId'], args.mcp_url,
                                    os.environ.get('CHECKOUT_SECRET'), args.checkout_db)
            if args.tracking:
                reader = stack.enter_context(connect(args.mcp_url, tracking=True))
                tracking = Tracking(reader, context.profile['customer']['customerId'])
            app = create_app(client, context, model_factory, port=args.port, provider=args.provider,
                             timeout=args.question_timeout, trace=args.trace, checkout=checkout, tracking=tracking)
            print(f'Gas a Casa — Demo: http://localhost:{args.port}', flush=True)
            print(('Cotizaciones y pedidos ficticios con confirmación explícita.' if checkout else 'Solo consultas ficticias.')
                  + ' Ctrl+C detiene la web. El cliente lo selecciona el servidor MCP.')
            if args.provider in {'bedrock', 'anthropic'}:
                print('Enviar una pregunta usa inferencia de pago; abrir la página no invoca el modelo.')
            uvicorn.run(app, host='localhost', port=args.port, access_log=False, log_level='critical',
                        proxy_headers=False, timeout_keep_alive=5, limit_concurrency=16)
        return 0
    except KeyboardInterrupt:
        return 0
    except DemoError as error:
        print(str(error), file=sys.stderr)
    except Exception:
        print('No se pudo iniciar la web. Revisa el puerto, MCP, PostgreSQL y la configuración del modelo. '
              'Consulta docs/workshops/07-spanish-web.md.', file=sys.stderr)
    return 1


if __name__ == '__main__':
    sys.exit(main())
