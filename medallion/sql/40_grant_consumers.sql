-- Medallion pilot, step 5 of 5. Read-only grants for the consumer logins.
-- Run as the RDS master user, connected to merge_db, after the reconcile DAG has created the Workspace views
-- and after 30_grant_dt.sql. It is safe to run again; re-run it after the first DataTransformer run if a
-- schema did not exist yet. The views run with the owner's rights, so the consumers need no access to the
-- tables behind them.
--   medallion_reporting   gold: ds_ws_orderreporting (clean orders and customers)
--   medallion_steward     quality: ds_ws_orderqualitymonitor (rejected orders with reasons)
\set ON_ERROR_STOP on
DO $$
DECLARE s text;
BEGIN
    FOR s IN SELECT nspname FROM pg_namespace WHERE nspname = 'ds_ws_orderreporting' LOOP
        EXECUTE format('GRANT USAGE ON SCHEMA %I TO medallion_reporting', s);
        EXECUTE format('GRANT SELECT ON ALL TABLES IN SCHEMA %I TO medallion_reporting', s);
        EXECUTE format('ALTER DEFAULT PRIVILEGES IN SCHEMA %I GRANT SELECT ON TABLES TO medallion_reporting', s);
    END LOOP;
    FOR s IN SELECT nspname FROM pg_namespace WHERE nspname = 'ds_ws_orderqualitymonitor' LOOP
        EXECUTE format('GRANT USAGE ON SCHEMA %I TO medallion_steward', s);
        EXECUTE format('GRANT SELECT ON ALL TABLES IN SCHEMA %I TO medallion_steward', s);
        EXECUTE format('ALTER DEFAULT PRIVILEGES IN SCHEMA %I GRANT SELECT ON TABLES TO medallion_steward', s);
    END LOOP;
END $$;

SELECT nspname FROM pg_namespace
WHERE nspname IN ('ds_ws_orderreporting', 'ds_ws_orderqualitymonitor') ORDER BY 1;
