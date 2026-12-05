-- Medallion pilot, step 1 of 5. Run as the RDS master user, connected to the "postgres" database.
--
-- Creates the shop source database and the four logins used by the medallion pilot. The passwords are NOT in
-- this file: psql reads them from environment variables of the process that runs it (see medallion/README.md):
--   SHOP_SOURCE_PASSWORD, SHOP_DT_PASSWORD, MEDALLION_REPORTING_PASSWORD, MEDALLION_STEWARD_PASSWORD
-- It is safe to run again; it creates what is missing and resets the passwords.
--
-- Login             Used by                                   Kubernetes Secret
-- shop_source       bronze ingestion job (reads shop_db)      shop-source        (model Credential)
-- shop_dt           OrderQualityCheck DataTransformer pod     shop-dt            (model Credential)
-- medallion_reporting  gold consumer (OrderReporting views)   none: kept outside the cluster
-- medallion_steward    data steward (OrderQualityMonitor)     none: kept outside the cluster
-- The merge credential (postgres-demo-merge) is the platform's own login. It is never given to shop_dt.
\set ON_ERROR_STOP on

\set shop_source_pw `printf '%s' "$SHOP_SOURCE_PASSWORD"`
\set shop_dt_pw `printf '%s' "$SHOP_DT_PASSWORD"`
\set medallion_reporting_pw `printf '%s' "$MEDALLION_REPORTING_PASSWORD"`
\set medallion_steward_pw `printf '%s' "$MEDALLION_STEWARD_PASSWORD"`

-- Stop if any password is empty.
SELECT (:'shop_source_pw' = '' OR :'shop_dt_pw' = '' OR :'medallion_reporting_pw' = ''
        OR :'medallion_steward_pw' = '') AS missing_password \gset
\if :missing_password
    \echo 'A password environment variable is empty. Nothing was changed.'
    \quit
\endif

SELECT format('CREATE ROLE %I LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE', r)
FROM (VALUES ('shop_source'), ('shop_dt'), ('medallion_reporting'), ('medallion_steward')) AS v(r)
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = v.r) \gexec

SELECT format('ALTER ROLE shop_source PASSWORD %L', :'shop_source_pw') \gexec
SELECT format('ALTER ROLE shop_dt PASSWORD %L', :'shop_dt_pw') \gexec
SELECT format('ALTER ROLE medallion_reporting PASSWORD %L', :'medallion_reporting_pw') \gexec
SELECT format('ALTER ROLE medallion_steward PASSWORD %L', :'medallion_steward_pw') \gexec

-- The source database. Only the ingestion login may connect to it.
SELECT 'CREATE DATABASE shop_db' WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = 'shop_db') \gexec
REVOKE CONNECT ON DATABASE shop_db FROM PUBLIC;
GRANT CONNECT ON DATABASE shop_db TO shop_source;

-- The merge database already exists (created by the setup walkthrough). The DataTransformer and the
-- consumers connect to it, and only get the schema grants in 30_grant_dt.sql and 40_grant_consumers.sql.
GRANT CONNECT ON DATABASE merge_db TO shop_dt, medallion_reporting, medallion_steward;

SELECT rolname, rolsuper, rolcreatedb, rolcreaterole, rolcanlogin FROM pg_roles
WHERE rolname IN ('shop_source', 'shop_dt', 'medallion_reporting', 'medallion_steward') ORDER BY 1;
