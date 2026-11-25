import { randomUUID, timingSafeEqual } from 'node:crypto';
import { execFile } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { confirmationToken, digest } from './checkout-auth.mjs';

const uuid = /^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/;
const messages = {
  INVALID_INPUT: 'Revisa los campos, productos y cantidades de la solicitud.',
  CUSTOMER_UNAVAILABLE: 'La cuenta no está aprobada para crear pedidos.',
  ADDRESS_NOT_FOUND: 'No se encontró esa dirección entre tus direcciones guardadas.',
  OUTSIDE_SERVICE_AREA: 'La dirección está fuera de las zonas de entrega de demostración.',
  PRODUCT_UNAVAILABLE: 'Uno de los productos no está disponible.',
  INSUFFICIENT_STOCK: 'No hay existencias suficientes. Solicita una nueva cotización.',
  QUOTE_NOT_FOUND: 'No se encontró esa cotización entre tus cotizaciones.',
  QUOTE_EXPIRED: 'La cotización venció. Solicita una nueva y vuelve a confirmarla.',
  QUOTE_CHANGED: 'Cambió el precio, el producto o la entrega. Solicita una nueva cotización.',
  CONFIRMATION_REQUIRED: 'Confirma la cotización desde el checkout local.',
  IDEMPOTENCY_CONFLICT: 'Esta clave de solicitud ya corresponde a otra cotización.',
  QUOTE_ALREADY_USED: 'Esta cotización ya fue utilizada. Recupera la solicitud original.'
};
const result = value => ({ content: [{ type: 'text', text: JSON.stringify(value) }], structuredContent: value });
const fail = code => { throw Object.assign(new Error(messages[code]), { businessCode: code }); };
const exact = (value, keys) => value && typeof value === 'object' && !Array.isArray(value)
  && Object.keys(value).length === keys.length && keys.every(key => Object.hasOwn(value, key));

function request(args) {
  if (!exact(args, ['address_id', 'items']) || typeof args.address_id !== 'string'
      || !args.address_id.length || args.address_id.length > 100
      || !Array.isArray(args.items) || args.items.length < 1 || args.items.length > 10)
    fail('INVALID_INPUT');

  const seen = new Set();
  for (const item of args.items) {
    if (!exact(item, ['sku', 'quantity']) || typeof item.sku !== 'string' || !/^[A-Z0-9-]{1,50}$/.test(item.sku)
        || !Number.isInteger(item.quantity) || item.quantity < 1 || item.quantity > 10 || seen.has(item.sku))
      fail('INVALID_INPUT');
    seen.add(item.sku);
  }
  return [...args.items].sort((a, b) => a.sku.localeCompare(b.sku));
}

function coverage(python, address, zones) {
  return new Promise((resolve, reject) => {
    const child = execFile(python, [fileURLToPath(new URL('./quote-coverage.py', import.meta.url))],
      { timeout: 5000, maxBuffer: 128 * 1024, windowsHide: true }, (error, stdout) => {
        if (error) return reject(new Error('No se pudo verificar la geometría de entrega.'));
        try { resolve(JSON.parse(stdout)); } catch { reject(new Error('Respuesta de geometría inválida.')); }
      });
    child.stdin.on('error', () => {});
    child.stdin.end(JSON.stringify({ address, zones }));
  });
}

export function createOrderService(pool, { secret, python }) {
  // Required only when the new bindings are explicitly wired in Forge.
  confirmationToken(secret, '', '', '', '');
  if (typeof python !== 'string' || !python) throw new Error('Configura CHECKOUT_PYTHON.');

  async function transaction(actor, call, operation) {
    if (!/^customer-[a-e]$/.test(actor?.customerId ?? '')) throw new Error('Cliente local inválido.');
    call.signal.throwIfAborted();
    const db = await pool.connect();
    try {
      await db.query('BEGIN');
      await db.query("SET LOCAL lock_timeout = '5s'");
      const customer = (await db.query('SELECT status FROM gas_demo.customers WHERE id=$1 FOR SHARE', [actor.customerId])).rows[0];
      if (customer?.status !== 'approved') fail('CUSTOMER_UNAVAILABLE');
      const value = await operation(db);
      call.signal.throwIfAborted();
      await db.query('COMMIT');
      return result(value);
    } catch (error) {
      await db.query('ROLLBACK').catch(() => {});
      if (Object.hasOwn(messages, error.businessCode))
        return { ...result({ code: error.businessCode, message: messages[error.businessCode] }), isError: true };
      throw error;
    } finally {
      db.release();
    }
  }

  async function price(db, actor, addressId, items) {
    const address = (await db.query(`SELECT id, label, latitude::float8 AS latitude,
      longitude::float8 AS longitude FROM gas_demo.addresses
      WHERE id=$1 AND customer_id=$2 FOR SHARE`, [addressId, actor.customerId])).rows[0];
    if (!address) fail('ADDRESS_NOT_FOUND');
    const zones = (await db.query(`SELECT id, name, delivery_fee_minor AS "deliveryFeeMinor", geometry
      FROM gas_demo.delivery_zones ORDER BY id FOR SHARE`)).rows;
    const zoneId = await coverage(python, address, zones);
    const zone = zones.find(item => item.id === zoneId);
    if (!zone) fail('OUTSIDE_SERVICE_AREA');
    const lines = [];
    // Canonical SKU order prevents deadlocks for overlapping baskets.
    for (const item of items) {
      const product = (await db.query(`SELECT p.sku, p.name, p.price_minor AS "unitPriceMinor", i.available
        FROM gas_demo.products p JOIN gas_demo.inventory i USING (sku)
        WHERE p.sku=$1 AND p.active FOR SHARE OF p FOR UPDATE OF i`, [item.sku])).rows[0];
      if (!product) fail('PRODUCT_UNAVAILABLE');
      if (product.available < item.quantity) fail('INSUFFICIENT_STOCK');
      lines.push({ sku: product.sku, productName: product.name, quantity: item.quantity,
        unitPriceMinor: product.unitPriceMinor, lineTotalMinor: product.unitPriceMinor * item.quantity });
    }
    const subtotalMinor = lines.reduce((sum, line) => sum + line.lineTotalMinor, 0);
    const totalMinor = subtotalMinor + zone.deliveryFeeMinor;
    if (!Number.isSafeInteger(totalMinor) || totalMinor > 2147483647) fail('INVALID_INPUT');
    return { address, zone: { id: zone.id, name: zone.name }, items: lines, currency: 'UYU',
      paymentMode: 'cash_on_delivery', subtotalMinor, deliveryFeeMinor: zone.deliveryFeeMinor, totalMinor };
  }

  return {
    async quoteOrder(actor, args, call) {
      return transaction(actor, call, async db => {
        const items = request(args);
        const snapshot = await price(db, actor, args.address_id, items);
        const id = randomUUID();
        const hash = digest(snapshot);
        const quote = (await db.query(`INSERT INTO gas_demo.quotes
          (id, customer_id, address_id, snapshot, digest, expires_at)
          VALUES ($1,$2,$3,$4,$5,clock_timestamp() + interval '10 minutes')
          RETURNING expires_at AS "expiresAt"`, [id, actor.customerId, args.address_id, snapshot, hash])).rows[0];
        return { quote: { id, customerId: actor.customerId, digest: hash,
          expiresAt: quote.expiresAt.toISOString(), ...snapshot }, synthetic: true };
      });
    },

    async createOrder(actor, args, call) {
      return transaction(actor, call, async db => {
        if (!exact(args, ['quote_id', 'idempotency_key', 'confirmation_token'])
            || !['quote_id', 'idempotency_key', 'confirmation_token'].every(key => typeof args[key] === 'string')
            || !uuid.test(args.quote_id) || !uuid.test(args.idempotency_key)
            || !/^[a-f0-9]{64}$/.test(args.confirmation_token)) fail('INVALID_INPUT');
        // Serialize one customer's retries even when two requests name different quotes.
        await db.query('SELECT pg_advisory_xact_lock(hashtextextended($1, 0))',
          [`${actor.customerId}:${args.idempotency_key}`]);
        const quote = (await db.query(`SELECT * FROM gas_demo.quotes WHERE id=$1 AND customer_id=$2 FOR UPDATE`,
          [args.quote_id, actor.customerId])).rows[0];
        if (!quote) fail('QUOTE_NOT_FOUND');
        const token = confirmationToken(secret, actor.customerId, quote.id, quote.digest, args.idempotency_key);
        if (!timingSafeEqual(Buffer.from(token, 'hex'), Buffer.from(args.confirmation_token, 'hex')))
          fail('CONFIRMATION_REQUIRED');
        const payloadHash = digest([quote.id, quote.digest]);
        const previous = (await db.query(`SELECT payload_hash, order_id FROM gas_demo.order_requests
          WHERE customer_id=$1 AND idempotency_key=$2`, [actor.customerId, args.idempotency_key])).rows[0];
        const receipt = async (id, replayed) => {
          const order = (await db.query(`SELECT id, tracking_number AS "trackingNumber", status,
            total_minor AS "totalMinor", currency FROM gas_demo.orders WHERE id=$1 AND customer_id=$2`,
          [id, actor.customerId])).rows[0];
          return { order, replayed, synthetic: true };
        };
        if (previous) {
          if (previous.payload_hash !== payloadHash) fail('IDEMPOTENCY_CONFLICT');
          return receipt(previous.order_id, true);
        }
        if (quote.order_id) fail('QUOTE_ALREADY_USED');
        const expired = (await db.query('SELECT clock_timestamp() >= $1 AS expired', [quote.expires_at])).rows[0].expired;
        if (expired) fail('QUOTE_EXPIRED');
        const snapshot = await price(db, actor, quote.address_id, quote.snapshot.items);
        if (digest(snapshot) !== quote.digest) fail('QUOTE_CHANGED');
        // Recheck after lock/geometry work; an expired quote never authorizes a new order.
        if ((await db.query('SELECT clock_timestamp() >= $1 AS expired', [quote.expires_at])).rows[0].expired)
          fail('QUOTE_EXPIRED');
        const sequence = (await db.query("SELECT nextval('gas_demo.order_number') AS n")).rows[0].n;
        const id = `ORD-DEMO-${String(sequence).padStart(4, '0')}`;
        const tracking = `SEG-DEMO-${String(sequence).padStart(4, '0')}`;
        const scenario = (await db.query(`SELECT demo_now FROM gas_demo.demo_metadata
          WHERE scenario_id='montevideo-v1' AND synthetic FOR SHARE`)).rows[0];
        if (!scenario) throw new Error('Inicializa el escenario sintético.');
        await db.query(`INSERT INTO gas_demo.orders (id,tracking_number,customer_id,address_id,address_snapshot,
          status,payment_mode,payment_status,currency,subtotal_minor,delivery_fee_minor,total_minor,created_at,updated_at)
          VALUES ($1,$2,$3,$4,$5,'confirmed','cash_on_delivery','due','UYU',$6,$7,$8,$9,$9)`,
        [id, tracking, actor.customerId, quote.address_id, snapshot.address, snapshot.subtotalMinor,
          snapshot.deliveryFeeMinor, snapshot.totalMinor, scenario.demo_now]);
        for (const [index, item] of snapshot.items.entries()) {
          await db.query(`INSERT INTO gas_demo.order_items VALUES ($1,$2,$3,$4,$5,$6,$7)`,
            [id, index + 1, item.sku, item.productName, item.quantity, item.unitPriceMinor, item.lineTotalMinor]);
          await db.query('UPDATE gas_demo.inventory SET available=available-$1 WHERE sku=$2', [item.quantity, item.sku]);
          await db.query('INSERT INTO gas_demo.inventory_reservations VALUES ($1,$2,$3)', [id, item.sku, item.quantity]);
        }
        await db.query(`INSERT INTO gas_demo.order_events VALUES ($1,1,'confirmed',$2,'Pedido ficticio confirmado; pago al entregar.')`, [id, scenario.demo_now]);
        await db.query('UPDATE gas_demo.quotes SET order_id=$1 WHERE id=$2', [id, quote.id]);
        await db.query('INSERT INTO gas_demo.order_requests VALUES ($1,$2,$3,$4,$5)',
          [actor.customerId, args.idempotency_key, payloadHash, quote.id, id]);
        return receipt(id, false);
      });
    }
  };
}
