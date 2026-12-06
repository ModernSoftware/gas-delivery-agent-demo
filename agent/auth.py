"""Application-owned OAuth client credentials. Credentials never enter model context."""
import asyncio
from dataclasses import dataclass, field
import json
import math
import os
import time
from urllib.parse import quote_plus, urlsplit

import httpx2


class AuthenticationError(Exception):
    """Controlled authentication failure, safe to display without provider payloads."""


@dataclass(frozen=True)
class ClientCredentials:
    endpoint: str
    token_url: str
    client_id: str
    secret: str = field(repr=False)
    scope: str = ''

    @classmethod
    def from_environment(cls, endpoint):
        mode = os.environ.get('GAS_MCP_AUTH', 'none')
        if mode == 'none':
            return None
        if mode != 'client_credentials':
            raise AuthenticationError('Configura GAS_MCP_AUTH=none o client_credentials.')
        values = [os.environ.get(key, '') for key in
                  ('MCPACK_TOKEN_URL', 'MCPACK_CLIENT_ID', 'MCPACK_CLIENT_SECRET', 'MCPACK_SCOPE')]
        if any(not value or len(value) > 4096 or any(ord(c) < 32 for c in value) for value in values):
            raise AuthenticationError('Completa la configuración OAuth del agente; consulta Workshop 11.')
        token_url, client_id, secret, scope = values
        try:
            url = urlsplit(token_url)
            _ = url.port
            permitted_http = (url.scheme == 'http' and url.hostname in {'localhost', '127.0.0.1', '::1'}
                              and os.environ.get('GAS_ALLOW_INSECURE_TOKEN_URL') == '1')
            valid = (url.scheme == 'https' or permitted_http) and url.hostname and not (
                url.username or url.password or url.query or url.fragment)
        except ValueError:
            valid = False
        if not valid:
            raise AuthenticationError('El endpoint OAuth requiere HTTPS; HTTP solo se permite explícitamente en loopback.')
        target = os.environ.get('MCPACK_MCP_URL')
        if target and target != endpoint:
            raise AuthenticationError('MCPACK_MCP_URL no coincide con --mcp-url. No se enviaron credenciales.')
        return cls(endpoint, token_url, client_id, secret, scope)


class ClientCredentialsAuth(httpx2.Auth):
    def __init__(self, config, token_client, clock=time.monotonic):
        self.config, self.token_client, self.clock = config, token_client, clock
        self._token = None
        self._expires = 0
        self._lock = asyncio.Lock()

    async def _access_token(self):
        async with self._lock:
            if self._token and self.clock() < self._expires:
                return self._token
            self._token = None
            started = self.clock()
            try:
                # OAuth Basic credentials are form-encoded before Basic encoding.
                auth = httpx2.BasicAuth(quote_plus(self.config.client_id), quote_plus(self.config.secret))
                async with self.token_client.stream('POST', self.config.token_url, auth=auth,
                        data={'grant_type': 'client_credentials', 'scope': self.config.scope}) as response:
                    if response.status_code != 200:
                        raise AuthenticationError('No se pudo obtener un token. Revisa cliente, secreto y scope en el IdP.')
                    body = bytearray()
                    async for chunk in response.aiter_bytes():
                        body.extend(chunk)
                        if len(body) > 65536:
                            raise AuthenticationError('La respuesta OAuth excede el límite permitido.')
                    data = json.loads(body)
                token, lifetime = data['access_token'], data['expires_in']
                if (not isinstance(token, str) or not 1 <= len(token) <= 16384
                        or any(ord(c) <= 32 or ord(c) >= 127 for c in token)
                        or data.get('token_type', '').lower() != 'bearer'
                        or isinstance(lifetime, bool) or not isinstance(lifetime, (int, float))
                        or not math.isfinite(lifetime) or not 0 < lifetime <= 86400):
                    raise ValueError()
                expires = started + lifetime - min(30, lifetime * 0.1)
                if expires <= self.clock():
                    raise ValueError()
                self._token, self._expires = token, expires
                return token
            except AuthenticationError:
                raise
            except Exception:
                raise AuthenticationError('No se pudo obtener un token válido del proveedor OAuth.') from None

    async def async_auth_flow(self, request):
        if str(request.url) != self.config.endpoint:
            raise AuthenticationError('Se rechazó enviar el token a un endpoint MCP diferente.')
        request.headers['Authorization'] = 'Bearer ' + await self._access_token()
        response = yield request
        if response.status_code == 401:
            # Never replay an application mutation automatically. Next call gets a fresh token.
            self._token = None
            self._expires = 0
