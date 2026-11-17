-- Constraint and ownership-query checks, independently executed in PostgreSQL.
-- Everything rolls back, including unexpected successes before an assertion.
BEGIN;
DO $tests$
BEGIN
  BEGIN
    UPDATE gas_demo.inventory SET available=-1 WHERE sku='EX-ACERO-13';
    RAISE EXCEPTION 'Negative inventory was accepted';
  EXCEPTION WHEN check_violation THEN NULL;
  END;
  BEGIN
    UPDATE gas_demo.order_items SET quantity=0,line_total_minor=0 WHERE order_id='ORD-DEMO-0001';
    RAISE EXCEPTION 'Zero quantity was accepted';
  EXCEPTION WHEN check_violation THEN NULL;
  END;
  BEGIN
    UPDATE gas_demo.orders SET total_minor=total_minor+1 WHERE id='ORD-DEMO-0001';
    RAISE EXCEPTION 'Inconsistent total was accepted';
  EXCEPTION WHEN check_violation THEN NULL;
  END;
  BEGIN
    UPDATE gas_demo.orders SET address_id='address-b' WHERE id='ORD-DEMO-0025';
    RAISE EXCEPTION 'Cross-customer delivery address was accepted';
  EXCEPTION WHEN foreign_key_violation THEN NULL;
  END;
  BEGIN
    UPDATE gas_demo.orders SET tracking_number='SEG-DEMO-0025' WHERE id='ORD-DEMO-0001';
    RAISE EXCEPTION 'Duplicate tracking number was accepted';
  EXCEPTION WHEN unique_violation THEN NULL;
  END;
  IF EXISTS (SELECT 1 FROM gas_demo.orders WHERE id='ORD-DEMO-0025' AND customer_id='customer-b') THEN
    RAISE EXCEPTION 'Owned lookup returned another customer order';
  END IF;
  IF (SELECT count(*) FROM gas_demo.orders WHERE customer_id='customer-a') <> 7 THEN
    RAISE EXCEPTION 'Expected seven fixture orders for Ana';
  END IF;
  IF EXISTS (SELECT 1 FROM gas_demo.orders WHERE customer_id='customer-c') THEN
    RAISE EXCEPTION 'Pending fixture customer should have no orders';
  END IF;
END $tests$;
ROLLBACK;
SELECT 'Database negative tests passed (rolled back)' AS result;
