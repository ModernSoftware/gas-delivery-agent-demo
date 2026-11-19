CREATE TABLE gas_demo.demo_metadata (
  scenario_id text PRIMARY KEY,
  fingerprint text NOT NULL,
  synthetic boolean NOT NULL CHECK (synthetic),
  demo_now timestamptz NOT NULL,
  locale text NOT NULL,
  timezone text NOT NULL
);

CREATE TABLE gas_demo.customers (
  id text PRIMARY KEY,
  customer_number text NOT NULL UNIQUE,
  display_name text NOT NULL,
  kind text NOT NULL CHECK (kind IN ('residential','small_business')),
  status text NOT NULL CHECK (status IN ('approved','pending_review','disabled')),
  email text NOT NULL UNIQUE
);

CREATE TABLE gas_demo.delivery_zones (
  id text PRIMARY KEY,
  name text NOT NULL,
  delivery_fee_minor integer NOT NULL CHECK (delivery_fee_minor >= 0),
  geometry jsonb NOT NULL CHECK (geometry->>'type' = 'Polygon')
);

CREATE TABLE gas_demo.addresses (
  id text PRIMARY KEY,
  customer_id text NOT NULL REFERENCES gas_demo.customers(id),
  label text NOT NULL,
  latitude numeric(9,6) NOT NULL CHECK (latitude BETWEEN -90 AND 90),
  longitude numeric(9,6) NOT NULL CHECK (longitude BETWEEN -180 AND 180),
  zone_id text REFERENCES gas_demo.delivery_zones(id),
  UNIQUE (id, customer_id)
);

CREATE TABLE gas_demo.products (
  sku text PRIMARY KEY,
  name text NOT NULL,
  category text NOT NULL CHECK (category IN ('cylinder_exchange','filled_cylinder','portable_stove')),
  material text CHECK (material IN ('steel','composite')),
  capacity_kg integer CHECK (capacity_kg > 0),
  price_minor integer NOT NULL CHECK (price_minor >= 0),
  currency text NOT NULL CHECK (currency = 'UYU'),
  active boolean NOT NULL DEFAULT true,
  CHECK ((category = 'portable_stove' AND capacity_kg IS NULL)
    OR (category <> 'portable_stove' AND capacity_kg IS NOT NULL AND material IS NOT NULL))
);

CREATE TABLE gas_demo.inventory (
  sku text PRIMARY KEY REFERENCES gas_demo.products(sku),
  available integer NOT NULL CHECK (available >= 0)
);

CREATE TABLE gas_demo.orders (
  id text PRIMARY KEY,
  tracking_number text NOT NULL UNIQUE,
  customer_id text NOT NULL REFERENCES gas_demo.customers(id),
  address_id text NOT NULL,
  address_snapshot jsonb NOT NULL,
  status text NOT NULL CHECK (status IN ('confirmed','assigned','out_for_delivery','delivered','cancelled')),
  payment_mode text NOT NULL CHECK (payment_mode = 'cash_on_delivery'),
  payment_status text NOT NULL CHECK (payment_status IN ('due','collected_simulated','void')),
  currency text NOT NULL CHECK (currency = 'UYU'),
  subtotal_minor integer NOT NULL CHECK (subtotal_minor >= 0),
  delivery_fee_minor integer NOT NULL CHECK (delivery_fee_minor >= 0),
  total_minor integer NOT NULL CHECK (total_minor = subtotal_minor + delivery_fee_minor),
  created_at timestamptz NOT NULL,
  updated_at timestamptz NOT NULL CHECK (updated_at >= created_at),
  FOREIGN KEY (address_id, customer_id) REFERENCES gas_demo.addresses(id, customer_id)
);
CREATE INDEX orders_customer_created ON gas_demo.orders(customer_id, created_at DESC, id);

CREATE TABLE gas_demo.order_items (
  order_id text NOT NULL REFERENCES gas_demo.orders(id),
  line_number integer NOT NULL CHECK (line_number > 0),
  sku text NOT NULL REFERENCES gas_demo.products(sku),
  product_name text NOT NULL,
  quantity integer NOT NULL CHECK (quantity BETWEEN 1 AND 10),
  unit_price_minor integer NOT NULL CHECK (unit_price_minor >= 0),
  line_total_minor integer NOT NULL CHECK (line_total_minor = quantity * unit_price_minor),
  PRIMARY KEY (order_id, line_number)
);

CREATE TABLE gas_demo.order_events (
  order_id text NOT NULL REFERENCES gas_demo.orders(id),
  sequence integer NOT NULL CHECK (sequence > 0),
  status text NOT NULL CHECK (status IN ('confirmed','assigned','out_for_delivery','delivered','cancelled')),
  occurred_at timestamptz NOT NULL,
  description text NOT NULL,
  PRIMARY KEY (order_id, sequence)
);
