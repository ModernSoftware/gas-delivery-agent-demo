-- Opt-in operator simulation. Seeded history and stock are never rewritten.
CREATE TABLE gas_demo.simulation_state (
  id boolean PRIMARY KEY DEFAULT true CHECK (id),
  tick integer NOT NULL DEFAULT 0 CHECK (tick >= 0),
  paused boolean NOT NULL DEFAULT true,
  heartbeat_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
INSERT INTO gas_demo.simulation_state (id) VALUES (true);

CREATE TABLE gas_demo.simulation_drivers (
  id text PRIMARY KEY,
  display_name text NOT NULL,
  zones text[] NOT NULL,
  capacity_units integer NOT NULL CHECK (capacity_units > 0),
  position jsonb NOT NULL,
  busy_until_tick integer NOT NULL DEFAULT 0
);
INSERT INTO gas_demo.simulation_drivers VALUES
  ('driver-a', 'Lucía · simulación', ARRAY['zone-a'], 10,
   '{"latitude":-34.904,"longitude":-56.174}', 2),
  ('driver-b', 'Mateo · simulación', ARRAY['zone-a','zone-b'], 20,
   '{"latitude":-34.908,"longitude":-56.158}', 0),
  ('driver-c', 'Sofía · simulación', ARRAY['zone-b'], 10,
   '{"latitude":-34.904,"longitude":-56.149}', 0);
ALTER TABLE gas_demo.simulation_drivers ADD COLUMN depot jsonb;
UPDATE gas_demo.simulation_drivers SET depot=position;
ALTER TABLE gas_demo.simulation_drivers ALTER COLUMN depot SET NOT NULL;

CREATE TABLE gas_demo.delivery_assignments (
  order_id text PRIMARY KEY REFERENCES gas_demo.orders(id),
  driver_id text NOT NULL REFERENCES gas_demo.simulation_drivers(id),
  units integer NOT NULL CHECK (units > 0),
  assigned_tick integer NOT NULL,
  departure_tick integer NOT NULL,
  arrival_tick integer NOT NULL,
  route jsonb NOT NULL CHECK (jsonb_typeof(route) = 'array'),
  zone_geometry jsonb NOT NULL,
  position jsonb NOT NULL,
  progress numeric NOT NULL DEFAULT 0 CHECK (progress BETWEEN 0 AND 1),
  completed boolean NOT NULL DEFAULT false,
  CHECK (assigned_tick < departure_tick AND departure_tick < arrival_tick)
);
CREATE UNIQUE INDEX one_active_delivery_per_driver
  ON gas_demo.delivery_assignments(driver_id) WHERE NOT completed;
