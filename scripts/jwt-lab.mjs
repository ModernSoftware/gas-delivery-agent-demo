// Synthetic local issuer/configuration only. Public deployment is a later workshop.
import { mkdir, writeFile, readFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { parseArgs } from 'node:util';
import { serveHttp } from '@modern-software/mcpack';
import { localConfig } from './lib/local-config.mjs';

const root = new URL('../', import.meta.url);
const issuerModule = new URL('../examples/jwt-lab/issuer.mjs', import.meta.resolve('@modern-software/mcpack'));
const command = process.argv[2];
let running;
try {
  if (command === 'prepare') {
    const folder = new URL('.jwt-lab/', root);
    await mkdir(folder, { mode: 0o700 }); // Refuse to overwrite earlier evidence/credentials.
    const issuer = 'http://localhost:5181/issuer';
    const resource = 'http://localhost:5180/mcp';
    const scope = `${resource}/invoke`;
    const jwt = { profile: 'cognito-m2m', issuer, jwksUri: `${issuer}/.well-known/jwks.json`,
      resource, clientIds: ['agent-a', 'agent-b'], requiredScopes: [scope],
      allowInsecureLoopback: true, clockToleranceSeconds: 0 };
    await writeFile(new URL('jwt.json', folder), JSON.stringify(jwt, null, 2)+'\n', { mode: 0o600, flag: 'wx' });
    for (const id of ['a', 'b']) {
      await writeFile(new URL(`agent-${id}.env`, folder), [
        'GAS_MCP_AUTH=client_credentials', 'GAS_ALLOW_INSECURE_TOKEN_URL=1',
        `MCPACK_MCP_URL=${resource}`, `MCPACK_TOKEN_URL=${issuer}/token`,
        `MCPACK_CLIENT_ID=agent-${id}`, `MCPACK_CLIENT_SECRET=lab-${id}-only`, `MCPACK_SCOPE=${scope}`, ''
      ].join('\n'), { mode: 0o600, flag: 'wx' });
    }
    console.log('Laboratorio sintético preparado en .jwt-lab. Sigue Workshop 11 para vincular clientes y arrancar Forge o MCPack.');
  } else if (command === 'issuer') {
    const { startLabIssuer } = await import(issuerModule.href);
    running = await startLabIssuer();
    console.log('Emisor sintético en localhost:5181. Credenciales públicas de laboratorio; no usar en producción.');
  } else if (command === 'serve') {
    localConfig();
    const { values } = parseArgs({ args: process.argv.slice(3), options: { config: { type: 'string', default: '.jwt-lab/jwt.json' } } });
    const jwt = JSON.parse(await readFile(values.config, 'utf8'));
    const url = new URL(jwt.resource);
    if (url.protocol !== 'http:' || url.hostname !== 'localhost' || url.pathname !== '/mcp'
        || url.search || url.hash || url.username || url.password || !url.port)
      throw new Error('Local resource required');
    process.env.GAS_IDENTITY_MODE = 'jwt';
    running = await serveHttp(fileURLToPath(new URL('gas-mcp-server/native/gas-delivery/mcpack.json', root)), {
      host: 'localhost', port: Number(url.port), jwt, diagnostic: () => {}
    });
    console.log(`MCP protegido: ${running.url}. Identidad resuelta en cada llamada; datos ficticios.`);
  } else throw new Error('Unknown command');
  if (running) {
    for (const signal of ['SIGINT', 'SIGTERM']) process.once(signal, () => { void running.close(); });
  }
} catch {
  console.error('No se pudo preparar/arrancar JWT. Revisa Workshop 11, los puertos, el intérprete Python, .env y la configuración. No se muestran credenciales.');
  await running?.close();
  process.exitCode = 1;
}
