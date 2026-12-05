-- Second phase: a change at the source, to prove data keeps moving through bronze, silver and gold.
-- Run in shop_db as the RDS master user after the first end-to-end check has passed.
--   O0032 is a new good order                       -> becomes clean
--   O0033 is a new bad order (currency CHF)         -> becomes poison (ORD-003)
--   O0028 is repaired at the source (JPY -> USD)    -> leaves poison, becomes clean (a steward's fix)
-- Expected after the next ingestion and DataTransformer run (medallion/expected_counts.json, "after_change"):
--   bronze orders 33, silver clean 26, poison rows 8 for 7 rejected orders.
\set ON_ERROR_STOP on
INSERT INTO orders (id, customer_id, order_date, amount, currency, status)
VALUES ('O0032', 'C0006', '2026-12-01', 64.25, 'USD', 'PLACED');
INSERT INTO orders (id, customer_id, order_date, amount, currency, status)
VALUES ('O0033', 'C0007', '2026-12-02', 80.00, 'CHF', 'PLACED');
UPDATE orders SET currency = 'USD' WHERE id = 'O0028';
