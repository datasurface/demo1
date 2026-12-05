-- Source row counts. Run in shop_db as shop_source (or the master user).
-- Initial load (10_shop_source.sql): customers 10, orders 31.
-- After 60_source_change.sql:         customers 10, orders 33.
SELECT 'customers' AS source_table, count(*) AS row_count FROM customers
UNION ALL SELECT 'orders', count(*) FROM orders;
