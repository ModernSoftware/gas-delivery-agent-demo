BEGIN;
SELECT pg_advisory_xact_lock(7171701);

DO $guard$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM gas_demo.demo_metadata
    WHERE scenario_id = 'montevideo-v1' AND synthetic
  ) THEN
    RAISE EXCEPTION 'Seed the synthetic Montevideo scenario first';
  END IF;
END $guard$;

-- Additional addresses owned by Ana. No existing address/order is changed.
INSERT INTO gas_demo.addresses (id, customer_id, label, latitude, longitude, zone_id)
VALUES
  ('address-a-zone-b', 'customer-a', 'Dirección ficticia de prueba en zona B', -34.900, -56.145, 'zone-b'),
  ('address-a-boundary', 'customer-a', 'Dirección ficticia en el borde de zona A', -34.900, -56.180, 'zone-a'),
  ('address-a-outside', 'customer-a', 'Dirección ficticia sin cobertura', -34.900, -56.190, NULL)
ON CONFLICT (id) DO NOTHING;

-- Reapplication preserves work, but a conflicting fixture must not silently pass.
DO $check$
BEGIN
  IF EXISTS (
    SELECT * FROM (VALUES
      ('address-a-zone-b', 'customer-a', -34.900::numeric, -56.145::numeric, 'zone-b'),
      ('address-a-boundary', 'customer-a', -34.900::numeric, -56.180::numeric, 'zone-a'),
      ('address-a-outside', 'customer-a', -34.900::numeric, -56.190::numeric, NULL::text)
    ) AS expected(id, customer_id, latitude, longitude, zone_id)
    EXCEPT
    SELECT id, customer_id, latitude, longitude, zone_id FROM gas_demo.addresses
  ) THEN
    RAISE EXCEPTION 'Coverage fixture IDs conflict with edited data; inspect those addresses';
  END IF;
END $check$;

COMMIT;
