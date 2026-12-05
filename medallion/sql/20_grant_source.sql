-- Medallion pilot, step 3 of 5. Run as the RDS master user, connected to shop_db, after 10_shop_source.sql.
-- shop_source may only read the two source tables. It cannot change them.
\set ON_ERROR_STOP on
GRANT USAGE ON SCHEMA public TO shop_source;
GRANT SELECT ON customers, orders TO shop_source;

SELECT 'customers' AS source_table, count(*) AS row_count FROM customers
UNION ALL SELECT 'orders', count(*) FROM orders;
