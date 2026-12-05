"""
Copyright (c) 2026 DataSurface Inc. All Rights Reserved.
Proprietary Software - See LICENSE.txt for terms.

OrderQualityCheck DataTransformer (adapted from the DataSurface Pilot Guide sample).

Reads the bronze orders and customers and writes two datasets:
  clean   every order that passes all rules
  poison  one row for each rule that an order fails, with a reason code and detail

Both datasets are written in the same run, so they always belong to the same batch. Each row carries
that batch in dt_batch_id.

A rule whose SQL evaluates to NULL counts as failed, so every input order is either clean or has at
least one poison row. No order is silently dropped.
"""

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import text

SOURCE_STORE = "ShopDB"
GROUP = "Inputs"
VALID_CURRENCIES = "('USD', 'EUR', 'GBP')"


def rules(col, customers: str):
    """(rule_id, reason_code, SQL that is TRUE for a bad order, reason_detail)"""
    return [
        ("ORD-001", "MISSING_REQUIRED", f"{col('order_date')} IS NULL", "order date is missing"),
        ("ORD-002", "OUT_OF_RANGE", f"{col('amount')} <= 0",
         "amount must be greater than zero"),
        ("ORD-003", "INVALID_FORMAT", f"{col('currency')} NOT IN {VALID_CURRENCIES}",
         "currency must be USD, EUR or GBP"),
        ("ORD-004", "UNKNOWN_REFERENCE",
         f"{col('customer_id')} IS NOT NULL AND NOT EXISTS "
         f"(SELECT 1 FROM {customers} c WHERE c.{col('id')} = o.{col('customer_id')})",
         "customer does not exist"),
        ("ORD-005", "MISSING_REQUIRED", f"{col('customer_id')} IS NULL", "customer is missing"),
    ]


def executeTransformer(connection: Any, dataset_mapping: Any) -> None:
    col = dataset_mapping.getOutputDataContainer().getNamingAdapter().fmtCol
    orders = dataset_mapping.getInputTableNameForDataset(GROUP, SOURCE_STORE, "orders")
    customers = dataset_mapping.getInputTableNameForDataset(GROUP, SOURCE_STORE, "customers")
    clean = dataset_mapping.getOutputTableNameForDataset("clean")
    poison = dataset_mapping.getOutputTableNameForDataset("poison")

    # SNAPSHOT output: each run writes the complete current image of both datasets.
    connection.execute(text(f"DELETE FROM {clean}"))
    connection.execute(text(f"DELETE FROM {poison}"))

    poisonCols = ", ".join(col(c) for c in (
        "source_row_number", "rule_id", "source_datastore", "source_dataset", "source_key_hash", "source_id",
        "reason_code", "reason_detail", "source_batch_in", "dt_batch_id", "detected_at"))
    params = {"store": SOURCE_STORE, "dataset": "orders",
              "batch": dataset_mapping.getBatchId(), "now": datetime.now(timezone.utc)}
    # Number the input rows in a stable order. The poison key uses this number, not the source key.
    numbered = (f"(SELECT i.*, ROW_NUMBER() OVER (ORDER BY i.{col('ds_surf_key_hash')}, i.{col('ds_surf_all_hash')}) "
                f"AS src_row FROM {orders} i)")
    checks = [(ruleId, reasonCode, f"CASE WHEN NOT ({isBad}) THEN 0 ELSE 1 END = 1", detail)
              for ruleId, reasonCode, isBad, detail in rules(col, customers)]
    for ruleId, reasonCode, failed, detail in checks:
        connection.execute(text(f"""
            INSERT INTO {poison} ({poisonCols})
            SELECT o.src_row, :rule_id, :store, :dataset, o.{col('ds_surf_key_hash')}, o.{col('id')},
                   :reason_code, :detail, o.{col('ds_surf_batch_in')}, :batch, :now
            FROM {numbered} o WHERE {failed}"""),
            {**params, "rule_id": ruleId, "reason_code": reasonCode, "detail": detail})

    anyFailed = " OR ".join(failed for _, _, failed, _ in checks)
    cleanCols = [col(c) for c in ("id", "customer_id", "order_date", "amount", "currency", "status")]
    connection.execute(text(
        f"INSERT INTO {clean} ({', '.join(cleanCols)}, {col('dt_batch_id')}) "
        f"SELECT {', '.join('o.' + c for c in cleanCols)}, :batch FROM {orders} o WHERE NOT ({anyFailed})"),
        {"batch": params["batch"]})
