"""Browser authorization-code credentials kept entirely in the application backend."""
import asyncio
import base64
from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
import secrets
import threading
import time
from urllib.parse import urlencode, urlsplit

import httpx
import httpx2
import jwt

from auth import AuthenticationError


FAILURE = 'No se pudo verificar la sesión. Inicia sesión de nuevo.'


@dataclass(frozen=True)
class BrowserConfig:
    issuer: str
    domain: str
    client_id: str
    resource: str
    scope: str
    origin: str
    allow_insecure_loopback: bool = False

    @classmethod
    def load(cls, path, endpoint, port):
        try:
            raw = Path(path).read_bytes()
            if len(raw) > 8192:
                raise ValueError()
            data = json.loads(raw)
            if set(data) - {'issuer', 'domain', 'clientId', 'resource', 'scope', 'origin', 'allowInsecureLoopback'}:
                raise ValueError()
            config = cls(data['issuer'], data['domain'], data['clientId'], data['resource'],
                         data['scope'], data['origin'], data.get('allowInsecureLoopback', False))
            config.validate(endpoint, port)
            return config
        except Exception:
            raise AuthenticationError('Revisa el archivo de login; consulta Workshop 12.') from None

    def validate(self, endpoint, port):
        if type(self.allow_insecure_loopback) is not bool:
            raise ValueError()
        if self.origin != f'http://localhost:{port}' or self.resource != endpoint:
            raise ValueError()
        target = urlsplit(self.resource)
        if (target.scheme != 'http' or target.hostname != 'localhost' or target.path != '/mcp'
                or not target.port):
            raise ValueError()
        for value in (self.issuer, self.domain, self.resource, self.origin):
            url = urlsplit(value)
            if (not isinstance(value, str) or len(value) > 2048 or not url.hostname
                    or url.username or url.password or url.query or url.fragment
                    or any(ord(c) <= 32 or ord(c) >= 127 for c in value) or '\\' in value):
                raise ValueError()
            local = url.hostname in {'localhost', '127.0.0.1', '::1'}
            if url.scheme != 'https' and not (url.scheme == 'http' and local and
                    (value in (self.origin, self.resource) or self.allow_insecure_loopback)):
                raise ValueError()
        if urlsplit(self.domain).path or self.issuer.endswith('/'):
            raise ValueError()
        if (not isinstance(self.client_id, str) or not 1 <= len(self.client_id) <= 256
                or any(ord(c) <= 32 or ord(c) >= 127 for c in self.client_id)):
            raise ValueError()
        if self.scope != self.resource + '/invoke':
            raise ValueError()

    @property
    def callback(self):
        return self.origin + '/auth/callback'

    @property
    def signed_out(self):
        return self.origin + '/auth/signed-out'

    @property
    def logout_url(self):
        return self.domain + '/logout?' + urlencode({'client_id': self.client_id, 'logout_uri': self.signed_out})

    def authorization_url(self, state, nonce, verifier):
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()
        return self.domain + '/oauth2/authorize?' + urlencode({
            'client_id': self.client_id, 'response_type': 'code', 'redirect_uri': self.callback,
            'scope': 'openid ' + self.scope, 'resource': self.resource,
            'state': state, 'nonce': nonce, 'code_challenge_method': 'S256', 'code_challenge': challenge,
            'prompt': 'login'
        })


class BrowserOAuth:
    """Configured endpoints only. Bounded JWKS cache and responses, no token-derived URLs."""
    def __init__(self, config, http=None):
        self.config = config
        self.http = http or httpx.Client(timeout=10, trust_env=False, follow_redirects=False)
        self.lock = threading.Lock()
        self.keys = {}
        self.keys_at = float('-inf')

    def close(self):
        self.http.close()

    def request_json(self, method, url, data=None):
        with self.http.stream(method, url, data=data) as response:
            if response.status_code != 200:
                raise AuthenticationError(FAILURE)
            raw = bytearray()
            for chunk in response.iter_bytes():
                raw.extend(chunk)
                if len(raw) > 65536:
                    raise AuthenticationError(FAILURE)
            result = json.loads(raw)
            if not isinstance(result, dict):
                raise AuthenticationError(FAILURE)
            return result

    def verify(self, token, *, identity=False, nonce=None):
        if (not isinstance(token, str) or not 1 <= len(token) <= 16384
                or any(ord(c) <= 32 or ord(c) >= 127 for c in token)):
            raise AuthenticationError(FAILURE)
        header = jwt.get_unverified_header(token)
        kid = header.get('kid')
        if (header.get('alg') != 'RS256' or not isinstance(kid, str) or not 1 <= len(kid) <= 256
                or any(key in header for key in ('jku', 'jwk', 'x5u', 'x5c', 'crit'))):
            raise AuthenticationError(FAILURE)
        with self.lock:
            age = time.monotonic() - self.keys_at
            if age > 300 or (kid not in self.keys and age > 30):
                data = self.request_json('GET', self.config.issuer + '/.well-known/jwks.json')
                rows = data.get('keys')
                if not isinstance(rows, list) or not 1 <= len(rows) <= 32:
                    raise AuthenticationError(FAILURE)
                keys = {}
                for row in rows:
                    if (row.get('kty') == 'RSA' and row.get('use', 'sig') == 'sig'
                            and row.get('alg', 'RS256') == 'RS256' and isinstance(row.get('kid'), str)
                            and not any(k in row for k in ('d', 'p', 'q'))):
                        if row['kid'] in keys:
                            raise AuthenticationError(FAILURE)
                        keys[row['kid']] = jwt.PyJWK.from_dict(row, algorithm='RS256').key
                self.keys, self.keys_at = keys, time.monotonic()
            key = self.keys.get(kid)
        if key is None:
            raise AuthenticationError(FAILURE)
        audience = self.config.client_id if identity else self.config.resource
        claims = jwt.decode(token, key, algorithms=['RS256'], issuer=self.config.issuer, audience=audience,
                            options={'require': ['iss', 'sub', 'exp', 'iat', 'aud', 'token_use']}, leeway=5)
        if (not isinstance(claims['sub'], str) or not 1 <= len(claims['sub']) <= 512
                or any(type(claims[k]) not in (int, float) or not math.isfinite(claims[k]) for k in ('exp', 'iat'))
                or claims['exp'] <= claims['iat'] or claims['exp'] <= time.time()):
            raise AuthenticationError(FAILURE)
        if identity:
            if claims['token_use'] != 'id' or (nonce is not None and claims.get('nonce') != nonce):
                raise AuthenticationError(FAILURE)
        elif (claims['token_use'] != 'access' or claims.get('client_id') != self.config.client_id
              or self.config.scope not in str(claims.get('scope', '')).split()):
            raise AuthenticationError(FAILURE)
        return claims

    def tokens(self, form, *, nonce=None, subject=None):
        try:
            data = self.request_json('POST', self.config.domain + '/oauth2/token',
                                     {**form, 'client_id': self.config.client_id})
            if str(data.get('token_type', '')).lower() != 'bearer':
                raise ValueError()
            access = self.verify(data.get('access_token'))
            identity = self.verify(data.get('id_token'), identity=True, nonce=nonce)
            if access['sub'] != identity['sub'] or (subject is not None and access['sub'] != subject):
                raise ValueError()
            if 'at_hash' in identity:
                digest = hashlib.sha256(data['access_token'].encode()).digest()[:16]
                if identity['at_hash'] != base64.urlsafe_b64encode(digest).rstrip(b'=').decode():
                    raise ValueError()
            refresh = data.get('refresh_token')
            if refresh is not None and (not isinstance(refresh, str) or not 1 <= len(refresh) <= 16384
                                        or any(ord(c) <= 32 or ord(c) >= 127 for c in refresh)):
                raise ValueError()
            return data['access_token'], refresh, access['exp'], access['sub']
        except Exception:
            raise AuthenticationError(FAILURE) from None

    def exchange(self, code, verifier, nonce):
        result = self.tokens({'grant_type': 'authorization_code', 'code': code,
                              'redirect_uri': self.config.callback, 'code_verifier': verifier}, nonce=nonce)
        if result[1] is None:
            raise AuthenticationError(FAILURE)
        return UserCredentials(self, *result)


class UserCredentials(httpx2.Auth):
    """One user's tokens shared only by that session's MCP transports across event loops."""
    def __init__(self, oauth, access, refresh, expiry, subject):
        self.oauth, self.endpoint, self.subject = oauth, oauth.config.resource, subject
        self._access, self._refresh, self._expiry = access, refresh, expiry
        self._lock = threading.Lock()
        self.closed = False

    def close(self):
        with self._lock:
            self.closed = True
            self._access = self._refresh = None

    def access_token(self):
        with self._lock:
            if self.closed:
                raise AuthenticationError(FAILURE)
            if time.time() >= self._expiry - 15:
                try:
                    access, refresh, expiry, _ = self.oauth.tokens(
                        {'grant_type': 'refresh_token', 'refresh_token': self._refresh}, subject=self.subject)
                    self._access, self._refresh, self._expiry = access, refresh or self._refresh, expiry
                except Exception:
                    self.closed = True
                    self._access = self._refresh = None
                    raise AuthenticationError(FAILURE) from None
            return self._access

    async def async_auth_flow(self, request):
        if str(request.url) != self.endpoint:
            raise AuthenticationError(FAILURE)
        request.headers['Authorization'] = 'Bearer ' + await asyncio.to_thread(self.access_token)
        response = yield request
        if response.status_code == 401:
            # Never replay a mutation on an authentication failure.
            await asyncio.to_thread(self.close)
