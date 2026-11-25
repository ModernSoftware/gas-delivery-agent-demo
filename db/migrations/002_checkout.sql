-- Wall-clock quote expiry is separate from the fixed historical scenario clock.
CREATE SEQUENCE gas_demo.order_number START 26 MAXVALUE 9999 NO CYCLE;

CREATE TABLE gas_demo.quotes (
  id uuid PRIMARY KEY,
  customer_id text NOT NULL REFERENCES gas_demo.customers(id),
  address_id text NOT NULL,
  snapshot jsonb NOT NULL CHECK (jsonb_typeof(snapshot) = 'object'),
  digest text NOT NULL CHECK (digest ~ '^[a-f0-9]{64}$'),
  created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  expires_at timestamptz NOT NULL,
  order_id text UNIQUE REFERENCES gas_demo.orders(id),
  CHECK (expires_at > created_at),
  FOREIGN KEY (address_id, customer_id) REFERENCES gas_demo.addresses(id, customer_id)
);

CREATE TABLE gas_demo.order_requests (
  customer_id text NOT NULL REFERENCES gas_demo.customers(id),
  idempotency_key uuid NOT NULL,
  payload_hash text NOT NULL,
  quote_id uuid NOT NULL REFERENCES gas_demo.quotes(id),
  order_id text NOT NULL UNIQUE REFERENCES gas_demo.orders(id),
  PRIMARY KEY (customer_id, idempotency_key)
);

CREATE TABLE gas_demo.inventory_reservations (
  order_id text NOT NULL REFERENCES gas_demo.orders(id),
  sku text NOT NULL REFERENCES gas_demo.products(sku),
  quantity integer NOT NULL CHECK (quantity BETWEEN 1 AND 10),
  PRIMARY KEY (order_id, sku)
);
