BEGIN;
SET TRANSACTION READ ONLY;
DO $verify$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM gas_demo.demo_metadata WHERE scenario_id='montevideo-v1' AND synthetic) THEN
    RAISE EXCEPTION 'Synthetic scenario is not initialized';
  END IF;
  IF (SELECT count(*) FROM gas_demo.customers WHERE id IN ('customer-a','customer-b','customer-c','customer-d','customer-e')) <> 5 THEN
    RAISE EXCEPTION 'Expected five fixture customers';
  END IF;
  IF (SELECT count(*) FROM gas_demo.orders WHERE id ~ '^ORD-DEMO-00(0[1-9]|1[0-9]|2[0-5])$') <> 25 THEN
    RAISE EXCEPTION 'Expected twenty-five fixture orders';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM gas_demo.orders WHERE id='ORD-DEMO-0025' AND customer_id='customer-a'
    AND status='out_for_delivery' AND total_minor=110000) THEN
    RAISE EXCEPTION 'Known active order does not match scenario';
  END IF;
  IF EXISTS (SELECT 1 FROM gas_demo.orders o LEFT JOIN gas_demo.order_items i ON i.order_id=o.id
    GROUP BY o.id,o.subtotal_minor HAVING count(i.order_id)=0 OR sum(i.line_total_minor)<>o.subtotal_minor) THEN
    RAISE EXCEPTION 'Order item sum differs from stored subtotal';
  END IF;
  IF EXISTS (SELECT 1 FROM gas_demo.orders o WHERE o.status IS DISTINCT FROM
    (SELECT e.status FROM gas_demo.order_events e WHERE e.order_id=o.id ORDER BY sequence DESC LIMIT 1)) THEN
    RAISE EXCEPTION 'Order status differs from final event';
  END IF;
  IF EXISTS (SELECT 1 FROM gas_demo.order_events e JOIN gas_demo.orders o ON o.id=e.order_id
    WHERE e.occurred_at<o.created_at OR e.occurred_at>o.updated_at) THEN
    RAISE EXCEPTION 'Event outside order timeline';
  END IF;
  IF EXISTS (SELECT 1 FROM gas_demo.delivery_assignments a JOIN gas_demo.orders o ON o.id=a.order_id
    WHERE (a.completed AND (o.status <> 'delivered' OR a.progress <> 1))
       OR (NOT a.completed AND o.status NOT IN ('assigned','out_for_delivery'))
       OR a.units <> (SELECT sum(quantity) FROM gas_demo.order_items WHERE order_id=a.order_id)
       OR NOT EXISTS (SELECT 1 FROM gas_demo.order_requests WHERE order_id=a.order_id)) THEN
    RAISE EXCEPTION 'Simulation assignment differs from persisted checkout/order state';
  END IF;
END $verify$;
SELECT 'Database checks passed' AS result,
  (SELECT count(*) FROM gas_demo.customers) AS customers,
  (SELECT count(*) FROM gas_demo.orders) AS orders,
  (SELECT count(*) FROM gas_demo.order_items) AS items;
COMMIT;
