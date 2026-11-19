import { createHash } from 'node:crypto';
import { fingerprint } from './scenario.mjs';

export function literal(value) {
  if (value === null)
    return 'NULL';

  if (typeof value === 'boolean')
    return value ? 'TRUE' : 'FALSE';

  if (typeof value === 'number') {
    if (!Number.isFinite(value))
      throw new Error('Non-finite SQL number');

    return String(value);
  }

  const text = typeof value === 'object' ? JSON.stringify(value) : String(value);

  if (text.includes('\0')) throw new Error('NUL is not supported');
  // Always set standard_conforming_strings=on in the executing transaction.
  return `'${text.replaceAll("'", "''")}'`;
}

function block(body) {
  const tag = `$demo_${createHash('sha256').update(body).digest('hex')}$`;

  if (body.includes(tag))
    throw new Error('SQL block delimiter collision');

  return `DO ${tag}\nBEGIN\n${body}\nEND\n${tag};`;
}

const transaction = body => `BEGIN;\nSET LOCAL standard_conforming_strings = on;\nSELECT pg_advisory_xact_lock(7171701);\n${body}\nCOMMIT;\n`;
const insert = (table, columns, rows) => `INSERT INTO gas_demo.${table} (${columns}) VALUES\n${rows.map(r => `(${r.map(literal).join(',')})`).join(',\n')};`;

export function migrationSql(migrations) {
  return transaction(`CREATE SCHEMA IF NOT EXISTS gas_demo;
    CREATE TABLE IF NOT EXISTS gas_demo.schema_migrations (name text PRIMARY KEY, checksum text NOT NULL);
    ${migrations.map(({ name, content }) => {
        const checksum = createHash('sha256').update(content).digest('hex');
        return block(`IF EXISTS (SELECT 1 FROM gas_demo.schema_migrations WHERE name=${literal(name)}) THEN
      IF NOT EXISTS (SELECT 1 FROM gas_demo.schema_migrations WHERE name=${literal(name)} AND checksum=${literal(checksum)}) THEN
        RAISE EXCEPTION 'Applied migration checksum changed; add a new migration instead';
      END IF;
      RETURN;
    END IF;
    ${content}
    INSERT INTO gas_demo.schema_migrations VALUES (${literal(name)},${literal(checksum)});`);
  }).join('\n')}`);
}

export function seedSql(d) {
  const hash = fingerprint(d);

  return transaction(block(`IF EXISTS (SELECT 1 FROM gas_demo.demo_metadata) THEN
    IF NOT EXISTS (SELECT 1 FROM gas_demo.demo_metadata WHERE scenario_id=${literal(d.scenarioId)} AND fingerprint=${literal(hash)} AND synthetic) THEN
      RAISE EXCEPTION 'Fixture changed or different scenario present; use the explicit local reset';
    END IF;
    RAISE NOTICE 'Scenario already seeded; preserving existing rows and user work';
    RETURN;
  END IF;
  ${insert('customers','id,customer_number,display_name,kind,status,email',d.customers.map(c => [c.id,c.number,c.name,c.kind,c.status,c.email]))}
  ${insert('delivery_zones','id,name,delivery_fee_minor,geometry',d.zones.map(z => [z.id,z.name,z.deliveryFeeMinor,z.geometry]))}
  ${insert('addresses','id,customer_id,label,latitude,longitude,zone_id',d.addresses.map(a => [a.id,a.customerId,a.label,a.latitude,a.longitude,a.zoneId]))}
  ${insert('products','sku,name,category,material,capacity_kg,price_minor,currency',d.products.map(p => [p.sku,p.name,p.category,p.material,p.capacityKg,p.priceMinor,d.currency]))}
  ${insert('inventory','sku,available',d.products.map(p => [p.sku,p.stock]))}
  ${insert('orders','id,tracking_number,customer_id,address_id,address_snapshot,status,payment_mode,payment_status,currency,subtotal_minor,delivery_fee_minor,total_minor,created_at,updated_at',d.orders.map(o => [o.id,o.trackingNumber,o.customerId,o.addressId,o.addressSnapshot,o.status,o.paymentMode,o.paymentStatus,o.currency,o.subtotalMinor,o.deliveryFeeMinor,o.totalMinor,o.createdAt,o.updatedAt]))}
  ${insert('order_items','order_id,line_number,sku,product_name,quantity,unit_price_minor,line_total_minor',d.items.map(i => [i.orderId,i.lineNumber,i.sku,i.productName,i.quantity,i.unitPriceMinor,i.lineTotalMinor]))}
  ${insert('order_events','order_id,sequence,status,occurred_at,description',d.events.map(e => [e.orderId,e.sequence,e.status,e.occurredAt,e.description]))}
  ${insert('demo_metadata','scenario_id,fingerprint,synthetic,demo_now,locale,timezone',[[d.scenarioId,hash,true,d.demoNow,d.locale,d.timezone]])}`));
}
