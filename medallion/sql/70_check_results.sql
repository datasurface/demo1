-- Checks the medallion results. Run it in merge_db as the RDS master user (it reads the Workspace views by
-- their aliases, so you do not need to know the generated names), for example:
--   psql -h "$POSTGRES_ENDPOINT" -U postgres -d merge_db -f medallion/sql/70_check_results.sql
-- Compare with medallion/expected_counts.json ("initial_load", or "after_change" after 60_source_change.sql).

\echo '== Bronze: rows in the DataTransformer input views (expect customers 10, orders 31) =='
SELECT format('SELECT %L AS view_name, count(*) AS row_count FROM %I.%I',
              table_schema || '.' || table_name, table_schema, table_name)
FROM information_schema.views
WHERE table_schema = 'ds_ws_orderqualitycheck'
ORDER BY table_name
\gexec

\echo '== Gold: clean orders and customers, OrderReporting (expect orders_live 24, customers_live 10) =='
SELECT 'orders_live' AS view_name, count(*) AS row_count FROM ds_ws_orderreporting.orders_live
UNION ALL
SELECT 'customers_live', count(*) FROM ds_ws_orderreporting.customers_live;

\echo '== Quality: poison rows and rejected orders, OrderQualityMonitor (expect 8 rows, 7 orders) =='
SELECT count(*) AS poison_rows, count(DISTINCT source_id) AS rejected_orders
FROM ds_ws_orderqualitymonitor.rejected_orders_live;

\echo '== Rejected orders by rule (expect ORD-001 1, ORD-002 3, ORD-003 2, ORD-004 1, ORD-005 1 poison rows) =='
SELECT rule_id, reason_code, reason_detail, count(*) AS poison_rows, count(DISTINCT source_id) AS orders
FROM ds_ws_orderqualitymonitor.rejected_orders_live
GROUP BY 1, 2, 3 ORDER BY 1;

\echo '== Orders that fail more than one rule (expect O0031: ORD-002, ORD-003) =='
SELECT source_id, string_agg(rule_id, ', ' ORDER BY rule_id) AS rules
FROM ds_ws_orderqualitymonitor.rejected_orders_live
GROUP BY 1 HAVING count(*) > 1 ORDER BY 1;

\echo '== Clean + rejected orders = bronze orders (expect clean 24 + rejected 7 = 31) =='
SELECT (SELECT count(*) FROM ds_ws_orderreporting.orders_live) AS clean_orders,
       (SELECT count(DISTINCT source_id) FROM ds_ws_orderqualitymonitor.rejected_orders_live) AS rejected_orders;

\echo '== Clean and poison come from the same DataTransformer run (expect one row, same_batch = t) =='
SELECT c.batches AS clean_batches, p.batches AS poison_batches, c.batches = p.batches AS same_batch
FROM (SELECT string_agg(DISTINCT dt_batch_id::text, ',') AS batches FROM ds_ws_orderreporting.orders_live) c,
     (SELECT string_agg(DISTINCT dt_batch_id::text, ',') AS batches FROM ds_ws_orderqualitymonitor.rejected_orders_live) p;
