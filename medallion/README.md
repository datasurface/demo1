# Medallion pilot model

A small bronze / silver / gold model for the `demo1` starter, adapted from the DataSurface Pilot Guide
(`docs/PilotGuide` in the DataSurface repository, v1.56.2). It runs on the AWS RTE (`rte_aws.py`, RDS PostgreSQL) and
on the local and Azure starter RTEs.

| File | What it is |
|---|---|
| `eco.py` | adds the governance zone `medallion_gz`, the team `shop_team`, and `SOURCE_DB_*` settings |
| `teams/shop_team.py` | bronze `ShopDB`, silver `OrdersChecked`, gold `OrderReporting`, quality `OrderQualityMonitor` |
| `dt/orders_quality.py` | the `OrderQualityCheck` DataTransformer code (clean + poison with reasons) |
| `Demo_PSP_dsg_platform_mapping.json` | one SCD4 assignment per Workspace group (required; the name is `<PSP name>_dsg_platform_mapping.json`) |
| `medallion/sql/` | database, login, source data, grant and check scripts |
| `medallion/expected_counts.json` | the expected row counts below, in machine-readable form |
| `test_medallion.py` | model shape, credential separation, and the DataTransformer rules on SQLite with these counts |

## The layers

**Bronze, `ShopDB`.** `customers` and `orders`, copied as they are by a `SQLSnapshotIngestion` from the `shop_db`
database every 5 minutes. Nothing is checked or changed, so the columns the rules look at are nullable. Ingestion
login: Secret `shop-source`.

**Silver, `OrdersChecked`.** Written by the `OrderQualityCheck` DataTransformer (workspace `OrderQualityCheck`, input
group `Inputs` on `ShopDB.orders` and `ShopDB.customers`, `SNAPSHOT` output, every 5 minutes). Two datasets from the same
run:

* `clean`: every order that passes all five rules.
* `poison`: one row per rule that an order fails, with `rule_id`, `reason_code`, `reason_detail` and the batch ids.

| Rule | Reason code | An order fails when |
|---|---|---|
| ORD-001 | MISSING_REQUIRED | `order_date` is missing |
| ORD-002 | OUT_OF_RANGE | `amount` is missing, zero or negative |
| ORD-003 | INVALID_FORMAT | `currency` is not exactly `USD`, `EUR` or `GBP` |
| ORD-004 | UNKNOWN_REFERENCE | `customer_id` is set but there is no such customer |
| ORD-005 | MISSING_REQUIRED | `customer_id` is missing |

A rule that evaluates to NULL counts as failed, so every order is either clean or has at least one poison row.

**Gold, `OrderReporting`.** Group `Clean`: `OrdersChecked.clean` as `orders_live` / `orders_full` and `ShopDB.customers`
as `customers_live` / `customers_full`. It cannot see raw orders or poison rows.

**Quality, `OrderQualityMonitor`** (not gold). Group `Poison`: `OrdersChecked.poison` as `rejected_orders_live` /
`rejected_orders_full`, for data stewards.

## Credentials and secrets (names only)

| Login / Secret | Kind | Used by | Access |
|---|---|---|---|
| `postgres-demo-merge` | model `Credential` (PSP) | platform jobs: ring 1, merge, reconcile | merge database owner. **Never given to the DataTransformer.** |
| `shop-source` | model `Credential`, Kubernetes Secret | bronze ingestion job | read-only on `shop_db.public.customers` and `.orders` |
| `shop-dt` | model `Credential` (`runAsCredential`), Kubernetes Secret | DataTransformer pod (runs `dt/orders_quality.py`) | `merge_db`: read on `ds_ws_orderqualitycheck`, read/write rows on `ds_ws_orderqualitycheck_meta` and `ds_dt_orderqualitycheck_orderqualitycheck`; nothing else |
| `git` | model `Credential` | platform jobs and DataTransformer code checkout | model repository token |
| `medallion_reporting` (role) | database login only | gold consumer | read-only on `ds_ws_orderreporting` |
| `medallion_steward` (role) | database login only | data steward | read-only on `ds_ws_orderqualitymonitor` |

The consumer logins are not DataSurface credentials, and no pod needs them: keep their passwords outside the cluster
(a chmod 600 file or AWS Secrets Manager). The DataTransformer declares only `shop-dt`; DataSurface 1.53+ gives a
DataTransformer pod only the credentials it declares. `test_medallion.py` fails if the DataTransformer's credentials are not
exactly `shop-dt`, or if any of the merge, source or DT Secret names collide.

The DataTransformer code is selected by `EnvRefReleaseSelector("ordersQualityRev")`, which resolves in the team's
`EnvironmentMap` to the same stable `vN.N.N-demo` tags as the runtime environment. Code reaches a DataTransformer only
through a published stable model release.

## Source data and expected row counts

`medallion/sql/10_shop_source.sql` creates 10 customers (`C0001`..`C0010`) and 31 orders. `O0001`..`O0024` are good.
`O0025`..`O0031` are deliberately bad:

| Order | Problem | Rules failed |
|---|---|---|
| O0025 | no order date | ORD-001 |
| O0026 | amount 0.00 | ORD-002 |
| O0027 | amount -15.50 | ORD-002 |
| O0028 | currency `JPY` | ORD-003 |
| O0029 | customer `C9999` does not exist | ORD-004 |
| O0030 | no customer | ORD-005 |
| O0031 | no amount and currency `usd` | ORD-002 and ORD-003 |

Expected counts after the first ingestion and DataTransformer run:

| Layer | Object | Rows |
|---|---|---|
| Source | `customers` / `orders` | 10 / 31 |
| Bronze | `ShopDB.customers` / `ShopDB.orders` | 10 / 31 |
| Silver | `OrdersChecked.clean` | 24 |
| Silver | `OrdersChecked.poison` | 8 rows for 7 rejected orders |
| Gold | `ds_ws_orderreporting.orders_live` / `customers_live` | 24 / 10 |
| Quality | `ds_ws_orderqualitymonitor.rejected_orders_live` | 8 rows, 7 distinct orders |

Poison rows by rule: ORD-001 1, ORD-002 3, ORD-003 2, ORD-004 1, ORD-005 1 (total 8). Clean 24 + rejected orders 7 =
31 bronze orders, with no order in both.

Second phase, `medallion/sql/60_source_change.sql`: adds good order `O0032`, adds bad order `O0033` (currency `CHF`),
and repairs `O0028` (`JPY` to `USD`). After the next run: source and bronze orders 33, clean 26 (gold `orders_live`
26), poison 8 rows for 7 rejected orders (`O0028` leaves the poison set, `O0033` joins it; ORD-003 is now `O0031` and
`O0033`), customers still 10.

Each Workspace dataset gets a live and a full view plus the two aliases. Per the Pilot Guide (`70_Gold.md`), expect 12
views in the two consumer schemas: eight in `ds_ws_orderreporting` (four for customers, four for orders) and four in
`ds_ws_orderqualitymonitor`. The input views of the DataTransformer are in `ds_ws_orderqualitycheck`. The reconcile DAG
creates views only once their tables exist and runs about every 15 minutes, so a view may appear one reconcile after
the first DataTransformer run. With this data and no changes before `60_source_change.sql`, `*_full` has the same count as
`*_live`.

## Deploying on AWS (extra steps beyond `setup-walkthrough-aws`)

The walkthrough builds the cluster, RDS, Airflow and the platform. For this model, add:

1. **Before the first model release.** In `eco.py` set `GIT_REPO_OWNER` / `GIT_REPO_NAME` and
   `SOURCE_DB_HOST` to the RDS endpoint (the source database lives on the same RDS instance as `merge_db`; use a separate
   instance if you want a real network hop). `git add teams dt Demo_PSP_dsg_platform_mapping.json` along with
   `eco.py rte_aws.py`. Tag a stable `vN.N.N-demo` release as the walkthrough does; the DataTransformer code is read from
   that tag.
2. **Create the logins, source database and source data** (after the walkthrough's `merge_db` step), as the RDS master user
   from a short-lived `postgres:17` pod (any `psql` 16 or newer works), with the four passwords in that pod's environment (never in the command text or in
   Git):
   `00_create_roles_and_databases.sql` (database `postgres`), then `10_shop_source.sql` and `20_grant_source.sql`
   (database `shop_db`).
3. **Create the two Kubernetes Secrets** next to the walkthrough's others, `shop-source` and `shop-dt`, each with `USER` and
   `PASSWORD` (`shop_source` / `shop_dt` and the passwords from step 2).
4. **Run the platform as the walkthrough says** (ring 1, then trigger `demo-psp_infrastructure`). The infrastructure run
   merges the model and generates the per-datastore DAGs. List them with `airflow dags list` rather than assuming names:
   expect the platform's ingestion DAG for `ShopDB`, a DataTransformer DAG and trigger for `OrderQualityCheck`, and the views
   reconcile DAG.
5. **Grants, after the reconcile has created the schemas.** Run `30_grant_dt.sql` and `40_grant_consumers.sql` in
   `merge_db`. If the DataTransformer log shows a permission error or the views are missing, the objects did not exist yet:
   re-run the grants, then trigger the reconcile DAG again after the first DataTransformer run.
6. **Verify.** Run `70_check_results.sql` in `merge_db` and compare with the table above; then run `60_source_change.sql`,
   wait for one ingestion plus one DataTransformer run (5 minutes each at most), and check the "after" counts and that
   `O0028` has moved from poison to clean.

## Notes

* Model pull requests to a deployed model repository are checked against the owner repository exactly, so an owner with a
  credential never matches. `eco.py` keeps demo1's existing owner declarations unchanged (`main_edit` with the `git`
  credential); the AWS walkthrough publishes releases directly and does not rely on the pull request check.
* Lint warns `unused key 'shop_db'` for the team's `EnvironmentMap`. The Pilot Guide sample warns the same way and the key is
  resolved correctly (the ingestion container resolves to `shop_db`, checked in the test run).
* This is a pilot: `NOT_PRODUCTION`, one RDS instance, source and platform sharing it.
