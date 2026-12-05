-- Medallion pilot, step 4 of 5. Grants for the shop_dt login that runs the OrderQualityCheck DataTransformer.
-- Run as the RDS master user, connected to merge_db, AFTER the platform's reconcile DAG has succeeded
-- (it creates the schemas and the output tables). It is safe to run again.
--   ds_ws_orderqualitycheck                     input views: read only
--   ds_ws_orderqualitycheck_meta                batch state handoff: read and write rows
--   ds_dt_orderqualitycheck_orderqualitycheck   output tables: read and write rows
-- The platform creates and owns all tables in these schemas. shop_dt never creates tables, and it has
-- no access to any other schema, in particular none to the platform's merge tables.
\set ON_ERROR_STOP on
DO $$
DECLARE s text;
BEGIN
    FOR s IN SELECT nspname FROM pg_namespace WHERE nspname = 'ds_ws_orderqualitycheck' LOOP
        EXECUTE format('GRANT USAGE ON SCHEMA %I TO shop_dt', s);
        EXECUTE format('GRANT SELECT ON ALL TABLES IN SCHEMA %I TO shop_dt', s);
        EXECUTE format('ALTER DEFAULT PRIVILEGES IN SCHEMA %I GRANT SELECT ON TABLES TO shop_dt', s);
    END LOOP;
    FOR s IN SELECT nspname FROM pg_namespace
             WHERE nspname IN ('ds_ws_orderqualitycheck_meta', 'ds_dt_orderqualitycheck_orderqualitycheck') LOOP
        EXECUTE format('GRANT USAGE ON SCHEMA %I TO shop_dt', s);
        EXECUTE format('GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA %I TO shop_dt', s);
        EXECUTE format('ALTER DEFAULT PRIVILEGES IN SCHEMA %I GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO shop_dt', s);
    END LOOP;
END $$;

-- Lists the schemas. Expect all three.
SELECT nspname FROM pg_namespace
WHERE nspname IN ('ds_ws_orderqualitycheck', 'ds_ws_orderqualitycheck_meta',
                  'ds_dt_orderqualitycheck_orderqualitycheck')
ORDER BY 1;
