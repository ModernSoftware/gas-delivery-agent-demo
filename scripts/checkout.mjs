// Trusted local checkout. This module and its secret are never model tools.
import { randomUUID } from 'node:crypto';
import { readFile, writeFile, mkdir } from 'node:fs/promises';
import { createInterface } from 'node:readline/promises';
import { pathToFileURL } from 'node:url';
import { parseArgs } from 'node:util';
import { resolve } from 'node:path';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { StreamableHTTPClientTransport } from '@modelcontextprotocol/sdk/client/streamableHttp.js';
import { mcpFetch } from './lib/mcp-auth.mjs';
import { confirmationToken } from '../gas-mcp-server/native/gas-delivery/services/checkout-auth.mjs';

const errors = new Set(['INVALID_INPUT', 'CUSTOMER_UNAVAILABLE', 'ADDRESS_NOT_FOUND', 'OUTSIDE_SERVICE_AREA',
  'PRODUCT_UNAVAILABLE', 'INSUFFICIENT_STOCK', 'QUOTE_NOT_FOUND', 'QUOTE_EXPIRED', 'QUOTE_CHANGED',
  'CONFIRMATION_REQUIRED', 'IDEMPOTENCY_CONFLICT', 'QUOTE_ALREADY_USED',
  'IDENTITY_REQUIRED', 'IDENTITY_NOT_LINKED', 'IDENTITY_MODE_MISMATCH']);
const safe = text => String(text).replace(/[\x00-\x1f\x7f-\x9f]/g, ' ');
const money = value => `UYU ${(value / 100).toLocaleString('es-UY', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

export function checkoutUrl(value) {
  const url = new URL(value);
  if (url.protocol !== 'http:' || !['localhost', '127.0.0.1', '[::1]'].includes(url.hostname)
      || url.username || url.password || url.search || url.hash || url.pathname !== '/mcp' || url.port === '0')
    throw new Error('Usa una URL local HTTP /mcp sin credenciales ni parámetros.');
  return url;
}

export async function checkout({ client, url, address, items, secret, ask, save, retry, print = console.log }) {
  const invoke = async (name, args) => {
    const r = await client.callTool({ name, arguments: args }, undefined, { timeout: 30000 });
    if (r.isError) {
      const code = r.structuredContent?.code;
      throw new Error(errors.has(code) ? `Checkout rechazado: ${code}. Consulta Workshop 8.` : 'No se pudo completar el checkout.');
    }
    if (!r.structuredContent) throw new Error('Respuesta MCP sin datos estructurados.');
    return r.structuredContent;
  };
  const profile = await invoke('get_my_profile', {});
  const customer = profile.customer;
  print(`Datos ficticios · ${safe(customer.displayName)} · ${safe(customer.customerNumber)}`);
  let record;
  if (retry) {
    if (retry.version !== 1 || retry.url !== url || retry.customerId !== customer.customerId)
      throw new Error('La solicitud guardada no corresponde a este servidor/cliente.');
    record = retry;
    print('Recuperando la solicitud ya confirmada; se reutiliza su clave original.');
  } else {
    // Validate the secret before creating even a quote. Never print or persist it.
    confirmationToken(secret, '', '', '', '');
    const q = (await invoke('quote_order', { address_id: address, items })).quote;
    if (q.customerId !== customer.customerId || q.currency !== 'UYU' || q.paymentMode !== 'cash_on_delivery'
        || !Number.isInteger(q.totalMinor) || q.totalMinor !== q.subtotalMinor + q.deliveryFeeMinor
        || q.items.reduce((sum, item) => sum + item.lineTotalMinor, 0) !== q.subtotalMinor)
      throw new Error('La cotización no coincide con el cliente o los importes esperados.');
    print(`Cotización ${q.id} · vence ${q.expiresAt} (UTC, reloj real).`);
    print(`Entrega: ${safe(q.address.label)} [${safe(q.address.id)}] · ${safe(q.zone.name)}.`);
    for (const item of q.items)
      print(`${item.quantity} × ${safe(item.productName)} [${safe(item.sku)}]: ${money(item.lineTotalMinor)}.`);
    print(`Productos: ${money(q.subtotalMinor)} · envío: ${money(q.deliveryFeeMinor)} · TOTAL: ${money(q.totalMinor)}.`);
    print('Pago en efectivo al entregar. No se cobra dinero. La cotización no reserva existencias.');
    const phrase = `CONFIRMAR ${q.id}`;
    if (await ask(`Escribe ${phrase} para crear el pedido ficticio; cualquier otra respuesta cancela: `) !== phrase) {
      print('No se creó ningún pedido.');
      return null;
    }
    const key = randomUUID();
    record = { version: 1, url, customerId: customer.customerId, args: { quote_id: q.id, idempotency_key: key,
      confirmation_token: confirmationToken(secret, customer.customerId, q.id, q.digest, key) } };
    // Persist before the first mutation. A timeout never triggers a new request/key.
    const path = await save(record);
    print(`Solicitud confirmada guardada en ${safe(path)}. Para recuperar: npm run checkout -- --retry "${safe(path)}" --mcp-url ${url}`);
  }
  const receipt = await invoke('create_order', record.args);
  print(`${receipt.replayed ? 'Pedido recuperado' : 'Pedido creado'}: ${safe(receipt.order.id)} · ${safe(receipt.order.trackingNumber)} · ${money(receipt.order.totalMinor)}.`);
  print('Pedido ficticio. Pago pendiente al entregar; sin ETA ni GPS en vivo.');
  return receipt;
}

async function main() {
  let client;
  let terminal;
  try {
    if (process.env.APP_ENV !== 'local') throw new Error('Este checkout requiere APP_ENV=local.');
    const { values } = parseArgs({ options: { 'mcp-url': { type: 'string', default: 'http://localhost:5173/mcp' },
      address: { type: 'string' }, item: { type: 'string', multiple: true }, retry: { type: 'string' } } });
    const url = checkoutUrl(values['mcp-url']).href;
    let retry;
    if (values.retry) {
      if (values.address || values.item) throw new Error('No combines --retry con una nueva compra.');
      retry = JSON.parse(await readFile(values.retry, 'utf8'));
    } else if (!values.address || !values.item?.length || !process.stdin.isTTY) {
      throw new Error('Usa una terminal interactiva: npm run checkout -- --address address-a --item EX-ACERO-13:1');
    }
    const items = values.item?.map(item => {
      const match = /^([A-Z0-9-]{1,50}):([1-9]|10)$/.exec(item);
      if (!match) throw new Error('Cada --item debe tener formato SKU:cantidad (1 a 10).');
      return { sku: match[1], quantity: Number(match[2]) };
    });
    client = new Client({ name: 'gas-trusted-local-checkout', version: '1.0.0' });
    const authenticatedFetch = await mcpFetch(url);
    await client.connect(new StreamableHTTPClientTransport(new URL(url), {
      requestInit: { redirect: 'error' },
      fetch: (input, init) => authenticatedFetch(input, { ...init, redirect: 'error',
        signal: init?.signal ? AbortSignal.any([init.signal, AbortSignal.timeout(35000)]) : AbortSignal.timeout(35000) })
    }));
    if (process.env.GAS_MCP_AUTH === 'client_credentials') {
      const resource = await client.readResource({ uri: 'mcpack://gas-delivery/demo_policy' });
      if (JSON.parse(resource.contents[0].text).identitySource !== 'verified_principal_mapping')
        throw new Error('Configura GAS_IDENTITY_MODE=jwt en el servidor; no se creó un pedido.');
    }
    terminal = createInterface({ input: process.stdin, output: process.stdout });
    await checkout({ client, url, address: values.address, items, secret: process.env.CHECKOUT_SECRET, retry,
      ask: question => terminal.question(question),
      async save(record) {
        await mkdir('artifacts', { recursive: true });
        const path = resolve(`artifacts/checkout-${record.args.idempotency_key}.json`);
        await writeFile(path, JSON.stringify(record, null, 2) + '\n', { flag: 'wx', mode: 0o600, flush: true });
        return path;
      }
    });
  } catch (error) {
    // Only our controlled messages; SDK/network exceptions can contain internals.
    const message = error?.message ?? '';
    const controlled = /^(Usa |Este checkout |No combines |Cada --item |Checkout rechazado: |La solicitud guardada |La cotización no |Respuesta MCP |Configura )/;
    console.error(controlled.test(message) ? message : 'No se pudo completar el checkout. Revisa Forge y Workshop 8. Si ya confirmaste, usa --retry con el archivo guardado; no inicies otra compra.');
    process.exitCode = 1;
  } finally {
    terminal?.close();
    await client?.close().catch(() => {});
  }
}

if (process.argv[1] && pathToFileURL(resolve(process.argv[1])).href === import.meta.url) await main();
