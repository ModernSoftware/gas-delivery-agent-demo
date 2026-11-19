import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';

export function loadScenario() {
  return JSON.parse(readFileSync(new URL('../../db/fixtures/montevideo.json', import.meta.url), 'utf8'));
}

// Fixed-clock history: never depends on the computer's wall clock or randomness.
export function buildDataset(scenario = loadScenario()) {
  const orders = [], items = [], events = [];
  const owners = ['customer-a', 'customer-b', 'customer-d', 'customer-e'];
  const statuses = ['delivered','delivered','cancelled','delivered','delivered'];

  const paths = {
    delivered: ['confirmed','assigned','out_for_delivery','delivered'],
    cancelled: ['confirmed','cancelled'],
    assigned: ['confirmed','assigned'],
    out_for_delivery: ['confirmed','assigned','out_for_delivery'],
  };

  const messages = {
    confirmed: 'Pedido de demostración confirmado', assigned: 'Repartidor simulado asignado',
    out_for_delivery: 'Pedido en reparto simulado', delivered: 'Entrega simulada completada',
    cancelled: 'Cancelación de demostración registrada',
  };

  const anchor = Date.parse(scenario.demoNow);

  for (let n = 1; n <= 25; n++) {
    const customerId = n === 25 ? 'customer-a' : n === 24 ? 'customer-b' : owners[(n - 1) % owners.length];
    const address = scenario.addresses.find(a => a.customerId === customerId);
    const zone = scenario.zones.find(z => z.id === address.zoneId);
    const status = n === 25 ? 'out_for_delivery' : n === 24 ? 'assigned' : statuses[(n - 1) % statuses.length];
    const product = n === 25 ? scenario.products[0] : scenario.products[(n - 1) % scenario.products.length];
    const quantity = n === 25 ? 1 : 1 + n % 2;
    const id = `ORD-DEMO-${String(n).padStart(4, '0')}`;
    // Historical amounts deliberately differ from today's catalog on some orders.
    const unitPriceMinor = product.priceMinor - (n < 20 ? 1000 : 0);
    const createdMs = n >= 24 ? anchor - (27 - n) * 3600000 : anchor - (26 - n) * 86400000;
    const eventPath = paths[status];
    const updatedMs = createdMs + (eventPath.length - 1) * 900000;

    const subtotalMinor = unitPriceMinor * quantity;
    orders.push({ id, trackingNumber: `SEG-DEMO-${String(n).padStart(4, '0')}`, customerId,
      addressId: address.id, addressSnapshot: { label: address.label, latitude: address.latitude, longitude: address.longitude },
      status, paymentMode: 'cash_on_delivery', paymentStatus: status === 'delivered' ? 'collected_simulated' : status === 'cancelled' ? 'void' : 'due',
      currency: scenario.currency, subtotalMinor, deliveryFeeMinor: zone.deliveryFeeMinor,
      totalMinor: subtotalMinor + zone.deliveryFeeMinor,
      createdAt: new Date(createdMs).toISOString(), updatedAt: new Date(updatedMs).toISOString() });
    items.push({ orderId: id, lineNumber: 1, sku: product.sku, productName: product.name, quantity,
      unitPriceMinor, lineTotalMinor: subtotalMinor });
    eventPath.forEach((s, i) => events.push({ orderId: id, sequence: i + 1, status: s,
      occurredAt: new Date(createdMs + i * 900000).toISOString(), description: messages[s] }));
  }

  const dataset = { ...scenario, orders, items, events };

  validateDataset(dataset);

  return dataset;
}

export function validateDataset(d) {
  const require = (ok, message) => { if (!ok) throw new Error(message); };

  require(d.synthetic === true && d.currency === 'UYU', 'Expected synthetic UYU scenario');
  require(Number.isFinite(Date.parse(d.demoNow)), 'Invalid demo clock');

  for (const [rows, key] of [[d.customers,'id'],[d.addresses,'id'],[d.zones,'id'],[d.products,'sku'],[d.orders,'id']]) {
    require(new Set(rows.map(r => r[key])).size === rows.length, `Duplicate ${key}`);
  }

  require(d.customers.some(c => c.id === d.defaultCustomerId && c.status === 'approved'), 'Invalid default customer');

  for (const c of d.customers) require(c.email.endsWith('@example.invalid'), 'Fixture email must be non-deliverable');
  for (const p of d.products) require(Number.isSafeInteger(p.priceMinor) && p.priceMinor >= 0 && Number.isSafeInteger(p.stock) && p.stock >= 0, 'Invalid product money/stock');

  for (const a of d.addresses) {
    require(d.customers.some(c => c.id === a.customerId), 'Unknown address owner');

    const zone = d.zones.find(z => z.id === a.zoneId);

    require(Boolean(zone), 'Unknown address zone');

    const ring = zone.geometry.coordinates[0];

    require(JSON.stringify(ring[0]) === JSON.stringify(ring.at(-1)), 'Zone ring must close');
    // Fixture polygons are intentionally rectangles; this is not the future geographic tool.
    require(a.longitude > Math.min(...ring.map(p => p[0])) && a.longitude < Math.max(...ring.map(p => p[0]))
      && a.latitude > Math.min(...ring.map(p => p[1])) && a.latitude < Math.max(...ring.map(p => p[1])), 'Fixture address outside expected zone');
  }

  for (const o of d.orders) {
    require(d.addresses.some(a => a.id === o.addressId && a.customerId === o.customerId), 'Order/address ownership mismatch');

    const lines = d.items.filter(i => i.orderId === o.id);

    require(lines.length > 0, 'Order has no items');

    for (const i of lines) {
      require(d.products.some(p => p.sku === i.sku), 'Unknown SKU');
      require(Number.isSafeInteger(i.quantity) && i.quantity > 0 && i.quantity <= 10, 'Invalid quantity');
      require(i.unitPriceMinor >= 0 && Number.isSafeInteger(i.unitPriceMinor), 'Invalid historical price');
      require(i.lineTotalMinor === i.unitPriceMinor * i.quantity, 'Incorrect line total');
    }

    require(lines.reduce((sum, i) => sum + i.lineTotalMinor, 0) === o.subtotalMinor, 'Incorrect subtotal');
    require(o.totalMinor === o.subtotalMinor + o.deliveryFeeMinor, 'Incorrect total');

    const timeline = d.events.filter(e => e.orderId === o.id);

    require(timeline.at(-1)?.status === o.status, 'Final event/status mismatch');
    require(timeline[0]?.occurredAt === o.createdAt && timeline.at(-1)?.occurredAt === o.updatedAt, 'Event timestamp mismatch');
    require(Date.parse(o.updatedAt) <= Date.parse(d.demoNow), 'Future event in fixed-clock fixture');
  }

  require(d.items.every(i => d.orders.some(o => o.id === i.orderId)), 'Orphan item');
  require(d.events.every(e => d.orders.some(o => o.id === e.orderId)), 'Orphan event');
}

export function fingerprint(dataset) {
  return createHash('sha256').update(JSON.stringify(dataset)).digest('hex');
}
