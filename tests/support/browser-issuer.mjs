// Test-only synthetic sign-in. No passwords, accounts or real provider calls.
import { createServer } from 'node:http';
import { createHash, randomBytes } from 'node:crypto';
import { generateKeyPair, exportJWK, SignJWT } from 'jose';

export async function startBrowserIssuer(resource, host = '127.0.0.1') {
  if (!['127.0.0.1', 'localhost'].includes(host)) throw new Error('Loopback issuer required');
  const { privateKey, publicKey } = await generateKeyPair('RS256');
  const jwk = { ...await exportJWK(publicKey), kid: 'browser-test', alg: 'RS256', use: 'sig' };
  const codes = new Map(), tickets = new Map(), refreshes = new Map();
  let domain;
  const issuer = () => domain + '/issuer';
  const random = () => randomBytes(32).toString('base64url');
  const send = (res, status, data, headers = {}) => {
    res.writeHead(status, { 'cache-control': 'no-store', ...headers });
    res.end(typeof data === 'string' ? data : JSON.stringify(data));
  };
  async function tokens(subject, nonce) {
    const sign = (use, aud, extras) => new SignJWT({ token_use: use, ...extras })
      .setProtectedHeader({ alg: 'RS256', kid: jwk.kid }).setIssuer(issuer()).setSubject(subject)
      .setAudience(aud).setIssuedAt().setExpirationTime('60s').sign(privateKey);
    const refresh = random();
    refreshes.set(refresh, { subject, nonce });
    return { token_type: 'Bearer', expires_in: 60, refresh_token: refresh,
      access_token: await sign('access', resource, { client_id: 'browser-app', scope: `${resource}/invoke` }),
      id_token: await sign('id', 'browser-app', { nonce }) };
  }
  const server = createServer((req, res) => {
    void (async () => {
      const url = new URL(req.url, domain);
      if (req.method === 'GET' && url.pathname === '/issuer/.well-known/jwks.json')
        return send(res, 200, { keys: [jwk] });
      if (req.method === 'GET' && url.pathname === '/oauth2/authorize') {
        const p = url.searchParams;
        if (p.get('client_id') !== 'browser-app' || p.get('resource') !== resource
            || p.get('scope') !== `openid ${resource}/invoke` || p.get('response_type') !== 'code'
            || p.get('code_challenge_method') !== 'S256' || !/^[A-Za-z0-9_-]{43}$/.test(p.get('code_challenge'))
            || !/^http:\/\/localhost:\d+\/auth\/callback$/.test(p.get('redirect_uri')))
          return send(res, 400, { error: 'invalid_request' });
        const ticket = random(); tickets.set(ticket, Object.fromEntries(p));
        return send(res, 200, `<!doctype html><html lang="es"><meta charset="utf-8"><title>Login sintético</title><h1>Usuarios ficticios</h1>
          <a href="/choose?ticket=${ticket}&user=ana">Ana Demo</a>
          <a href="/choose?ticket=${ticket}&user=comercio">Comercio Demo</a>
          <a href="/choose?ticket=${ticket}&user=unbound">Sin vínculo</a></html>`, { 'content-type': 'text/html; charset=utf-8' });
      }
      if (req.method === 'GET' && url.pathname === '/choose') {
        const ticket = url.searchParams.get('ticket'), user = url.searchParams.get('user');
        const pending = tickets.get(ticket); tickets.delete(ticket);
        if (!pending || !['ana','comercio','unbound'].includes(user)) return send(res, 400, {});
        const code = random(); codes.set(code, { ...pending, subject: `user-${user}` });
        return send(res, 302, '', { location: pending.redirect_uri + '?' + new URLSearchParams({ code, state: pending.state }) });
      }
      if (req.method === 'GET' && url.pathname === '/logout') {
        const target = url.searchParams.get('logout_uri');
        if (!/^http:\/\/localhost:\d+\/auth\/signed-out$/.test(target)) return send(res, 400, {});
        return send(res, 302, '', { location: target });
      }
      if (req.method !== 'POST' || url.pathname !== '/oauth2/token') return send(res, 404, {});
      let raw = '';
      for await (const chunk of req) { raw += chunk; if (raw.length > 8192) return send(res, 413, {}); }
      const p = new URLSearchParams(raw);
      if (p.get('client_id') !== 'browser-app') return send(res, 400, {});
      if (p.get('grant_type') === 'authorization_code') {
        const code = p.get('code'), pending = codes.get(code); codes.delete(code);
        const challenge = createHash('sha256').update(p.get('code_verifier') ?? '').digest('base64url');
        if (!pending || pending.code_challenge !== challenge || pending.redirect_uri !== p.get('redirect_uri'))
          return send(res, 400, { error: 'invalid_grant' });
        return send(res, 200, await tokens(pending.subject, pending.nonce));
      }
      if (p.get('grant_type') === 'refresh_token') {
        const token = p.get('refresh_token'), data = refreshes.get(token); refreshes.delete(token);
        if (!data) return send(res, 400, { error: 'invalid_grant' });
        return send(res, 200, await tokens(data.subject, data.nonce));
      }
      return send(res, 400, { error: 'unsupported_grant_type' });
    })().catch(() => { if (!res.headersSent) send(res, 400, {}); else res.destroy(); });
  });
  server.requestTimeout = 5000;
  await new Promise(resolve => server.listen(0, host, resolve));
  // 127.0.0.1 issuer -> localhost app is genuinely cross-site in the browser.
  domain = `http://${host}:${server.address().port}`;
  return { domain, issuer: issuer(), close: () => new Promise(resolve => { server.closeAllConnections(); server.close(resolve); }) };
}
