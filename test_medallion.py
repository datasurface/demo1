"""
Copyright (c) 2026 DataSurface Inc. All Rights Reserved.
Proprietary Software - See LICENSE.txt for terms.

Tests for the medallion pilot model (teams/shop_team.py, dt/orders_quality.py, medallion/).

  * model shape: bronze ShopDB, silver OrdersChecked written by a DataTransformer, gold OrderReporting
  * credential separation: the DataTransformer never runs as, or gets, the merge credential
  * the DataTransformer's rules, run against SQLite with the pilot source data, give the row counts that
    are written down in medallion/expected_counts.json
"""

import json
import re
import sqlite3
import unittest
import warnings
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

from sqlalchemy import create_engine, text

import eco
import rte_aws
import rte_azure
import rte_demo
from dt import orders_quality
from datasurface.dsl import DataTransformer, DataTransformerOutput, Ecosystem, Workspace
from datasurface.platforms.yellow import YellowPlatformServiceProvider
from datasurface.security import Credential

ROOT = Path(__file__).parent
SQL_DIR = ROOT / "medallion" / "sql"
EXPECTED = json.loads((ROOT / "medallion" / "expected_counts.json").read_text())


def secretName(credential: Credential) -> str:
    """Kubernetes Secret name that Yellow derives from a credential name."""
    name = credential.name.lower().replace("_", "-").replace(" ", "-")
    name = re.sub(r"[^a-z0-9-]", "", name)
    return re.sub(r"-+", "-", name).strip("-")


class FakeNamingAdapter:
    def fmtCol(self, name: str) -> str:
        return name.lower()


class FakeContainer:
    def getNamingAdapter(self) -> FakeNamingAdapter:
        return FakeNamingAdapter()


class FakeDatasetMapping:
    """Just enough of the DataTransformer's dataset mapping to run executeTransformer on SQLite."""

    def getOutputDataContainer(self) -> FakeContainer:
        return FakeContainer()

    def getInputTableNameForDataset(self, group: str, store: str, dataset: str) -> str:
        assert (group, store) == (orders_quality.GROUP, orders_quality.SOURCE_STORE)
        return f"in_{dataset}"

    def getOutputTableNameForDataset(self, dataset: str) -> str:
        return f"out_{dataset}"

    def getBatchId(self) -> int:
        return 1


def loadMedallionEcosystem() -> Ecosystem:
    ecosystem = eco.createEcosystem()
    tree = ecosystem.lintAndHydrateCaches()
    assert not tree.hasErrors(), "medallion model failed lint"
    return ecosystem


class TestMedallionModel(unittest.TestCase):
    def setUp(self) -> None:
        self.ecosystem = loadMedallionEcosystem()
        self.team = self.ecosystem.getZoneOrThrow("medallion_gz").getTeamOrThrow("shop_team")

    def test_layers_exist(self) -> None:
        self.assertEqual({"ShopDB", "OrdersChecked"}, set(self.team.dataStores.keys()))
        bronze = self.team.dataStores["ShopDB"]
        self.assertEqual({"customers", "orders"}, set(bronze.datasets.keys()))
        self.assertIsNotNone(bronze.cmd)  # bronze is ingested from the source database
        # The EnvRef "shop_db" resolves in the "demo" runtime environment to the shop source database.
        self.assertEqual("shop_db", bronze.cmd.dataContainer.key)  # type: ignore[union-attr, attr-defined]
        container = self.team.envMaps["demo"].dataContainers[frozenset(["shop_db"])]
        self.assertEqual("shop_db", container.databaseName)  # type: ignore[attr-defined]
        silver = self.team.dataStores["OrdersChecked"]
        self.assertEqual({"clean", "poison"}, set(silver.datasets.keys()))
        self.assertIsInstance(silver.cmd, DataTransformerOutput)  # silver is the DataTransformer's output
        self.assertEqual({"OrderQualityCheck", "OrderReporting", "OrderQualityMonitor"}, set(self.team.workspaces.keys()))

    def test_gold_reads_only_clean_orders_and_customers(self) -> None:
        gold: Workspace = self.team.workspaces["OrderReporting"]
        sinks = {(s.storeName, s.datasetName) for dsg in gold.dsgs.values() for s in dsg.sinks.values()}
        self.assertEqual({("OrdersChecked", "clean"), ("ShopDB", "customers")}, sinks)
        # Gold has no access to the raw orders or to the poison rows.
        self.assertNotIn(("ShopDB", "orders"), sinks)
        self.assertNotIn(("OrdersChecked", "poison"), sinks)

    def test_data_transformer_is_snapshot_with_trigger(self) -> None:
        workspace: Workspace = self.team.workspaces["OrderQualityCheck"]
        dt: DataTransformer = workspace.dataTransformer  # type: ignore[assignment]
        self.assertIsNotNone(dt)
        self.assertEqual("OrdersChecked", dt.outputDatastore.name)
        self.assertIsNotNone(dt.trigger)

    def test_credentials_are_separate(self) -> None:
        for name, rte_factory in (("local", rte_demo.createDemoPSP), ("aws", rte_aws.createDemoPSP),
                                  ("azure", rte_azure.createDemoPSP)):
            with self.subTest(rte=name):
                psp: YellowPlatformServiceProvider = rte_factory()
                merge = psp.mergeRW_Credential
                workspace: Workspace = self.team.workspaces["OrderQualityCheck"]
                dt: DataTransformer = workspace.dataTransformer  # type: ignore[assignment]
                bronze_cred = self.team.dataStores["ShopDB"].cmd.credential  # type: ignore[union-attr]
                dt_credentials: List[Credential] = [dt.runAsCredential] + list(dt.extraCredentials or [])
                names = {secretName(c) for c in dt_credentials}
                # The DataTransformer runs user code: it must never get the merge credential or the git
                # credential, and must not share a login with the source reader.
                self.assertEqual({"shop-dt"}, names)
                self.assertNotIn(secretName(merge), names)
                self.assertNotEqual(secretName(merge), secretName(bronze_cred))
                self.assertNotEqual(secretName(dt.runAsCredential), secretName(bronze_cred))
                self.assertEqual("shop-source", secretName(bronze_cred))

    def test_platform_mapping_covers_every_workspace_group(self) -> None:
        mapping = json.loads((ROOT / "Demo_PSP_dsg_platform_mapping.json").read_text())
        mapped = {(m["workspace"], m["dsgName"]) for m in mapping}
        expected = {(ws.name, dsg.name) for ws in self.team.workspaces.values() for dsg in ws.dsgs.values()}
        self.assertEqual(expected, mapped)

    def test_sql_files_contain_no_password_literals(self) -> None:
        for path in sorted(SQL_DIR.glob("*.sql")):
            body = path.read_text()
            self.assertIsNone(re.search(r"PASSWORD\s+'", body, re.IGNORECASE), f"{path.name} has a password literal")
        # The grant scripts for the DataTransformer and consumers never reference the merge login.
        for name in ("30_grant_dt.sql", "40_grant_consumers.sql"):
            self.assertNotIn("postgres-demo-merge", (SQL_DIR / name).read_text())


def statements(script: str) -> List[str]:
    return [s.strip() for s in re.split(r";\s*\n", script) if s.strip() and not s.strip().startswith("--")]


def runSqlFile(conn: sqlite3.Connection, name: str) -> None:
    body = "\n".join(line for line in (SQL_DIR / name).read_text().splitlines()
                     if not line.startswith("--") and not line.startswith("\\"))
    conn.executescript(body)


class TestMedallionTransformer(unittest.TestCase):
    """Runs the real DataTransformer code on SQLite with the pilot source data."""

    def setUp(self) -> None:
        self.source = sqlite3.connect(":memory:")
        runSqlFile(self.source, "10_shop_source.sql")
        self.engine = create_engine("sqlite://")

    def tearDown(self) -> None:
        self.engine.dispose()
        self.source.close()

    def loadBronze(self) -> None:
        """Emulate bronze: copy the source rows and add the platform's hash and batch columns."""
        with self.engine.begin() as c:
            for table in ("orders", "customers"):
                c.execute(text(f"DROP TABLE IF EXISTS in_{table}"))
            c.execute(text("CREATE TABLE in_customers (id TEXT, name TEXT, email TEXT, country TEXT, "
                           "ds_surf_key_hash TEXT, ds_surf_all_hash TEXT, ds_surf_batch_in INTEGER)"))
            c.execute(text("CREATE TABLE in_orders (id TEXT, customer_id TEXT, order_date TEXT, amount NUMERIC, "
                           "currency TEXT, status TEXT, ds_surf_key_hash TEXT, ds_surf_all_hash TEXT, "
                           "ds_surf_batch_in INTEGER)"))
            for row in self.source.execute("SELECT id, name, email, country FROM customers"):
                c.execute(text("INSERT INTO in_customers VALUES (:a, :b, :c, :d, :h, :h, 1)"),
                          dict(zip("abcd", row), h=f"key-{row[0]}"))
            for row in self.source.execute("SELECT id, customer_id, order_date, amount, currency, status FROM orders"):
                c.execute(text("INSERT INTO in_orders VALUES (:a, :b, :c, :d, :e, :f, :h, :h, 1)"),
                          dict(zip("abcdef", row), h=f"key-{row[0]}"))
            for table in ("out_clean", "out_poison"):
                c.execute(text(f"DROP TABLE IF EXISTS {table}"))
            c.execute(text("CREATE TABLE out_clean (id TEXT, customer_id TEXT, order_date TEXT, amount NUMERIC, "
                           "currency TEXT, status TEXT, dt_batch_id INTEGER)"))
            c.execute(text("CREATE TABLE out_poison (source_row_number INTEGER, rule_id TEXT, source_datastore TEXT, "
                           "source_dataset TEXT, source_key_hash TEXT, source_id TEXT, reason_code TEXT, "
                           "reason_detail TEXT, source_batch_in INTEGER, dt_batch_id INTEGER, detected_at TEXT)"))

    def runTransformer(self) -> Dict[str, Any]:
        self.loadBronze()
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)  # sqlite3 datetime adapter on Python 3.12
            with self.engine.begin() as c:
                orders_quality.executeTransformer(c, FakeDatasetMapping())
        with self.engine.connect() as c:
            clean = {r[0] for r in c.execute(text("SELECT id FROM out_clean"))}
            poison: List[Tuple[str, str]] = [(r[0], r[1]) for r in c.execute(text("SELECT source_id, rule_id FROM out_poison"))]
            customers = c.execute(text("SELECT count(*) FROM in_customers")).scalar_one()
            orders = c.execute(text("SELECT count(*) FROM in_orders")).scalar_one()
        return {"clean": clean, "poison": poison, "customers": customers, "orders": orders}

    def assertMatches(self, result: Dict[str, Any], expected: Dict[str, Any]) -> None:
        poison: List[Tuple[str, str]] = result["poison"]
        clean: Set[str] = result["clean"]
        self.assertEqual(expected["bronze"]["ShopDB.customers"], result["customers"])
        self.assertEqual(expected["bronze"]["ShopDB.orders"], result["orders"])
        self.assertEqual(expected["silver"]["OrdersChecked.clean"], len(clean))
        self.assertEqual(expected["silver"]["OrdersChecked.poison_rows"], len(poison))
        rejected = {order for order, _ in poison}
        self.assertEqual(expected["silver"]["rejected_orders"], len(rejected))
        self.assertEqual(sorted(expected["rejected_order_ids"]), sorted(rejected))
        # Gold reads the clean dataset and bronze customers, so its counts are those two.
        self.assertEqual(expected["gold"]["OrderReporting.orders_live"], len(clean))
        self.assertEqual(expected["gold"]["OrderReporting.customers_live"], result["customers"])
        self.assertEqual(expected["quality_monitor"]["OrderQualityMonitor.rejected_orders_live_rows"], len(poison))
        by_rule: Dict[str, int] = {}
        for _, rule in poison:
            by_rule[rule] = by_rule.get(rule, 0) + 1
        self.assertEqual(expected["poison_rows_by_rule"], by_rule)
        multi: Dict[str, List[str]] = {}
        for order, rule in poison:
            multi.setdefault(order, []).append(rule)
        self.assertEqual(expected["orders_failing_more_than_one_rule"],
                         {o: sorted(r) for o, r in multi.items() if len(r) > 1})
        # No order is silently dropped, and no order is both clean and poison.
        self.assertEqual(result["orders"], len(clean) + len(rejected))
        self.assertFalse(clean & rejected)

    def test_initial_load_counts(self) -> None:
        self.assertEqual(EXPECTED["initial_load"]["source"]["orders"],
                         self.source.execute("SELECT count(*) FROM orders").fetchone()[0])
        self.assertMatches(self.runTransformer(), EXPECTED["initial_load"])

    def test_counts_after_source_change(self) -> None:
        runSqlFile(self.source, "60_source_change.sql")
        self.assertEqual(EXPECTED["after_change"]["source"]["orders"],
                         self.source.execute("SELECT count(*) FROM orders").fetchone()[0])
        self.assertMatches(self.runTransformer(), EXPECTED["after_change"])

    def test_snapshot_output_is_rewritten_not_appended(self) -> None:
        self.runTransformer()
        result = self.runTransformer()  # a second run must give the same counts
        self.assertMatches(result, EXPECTED["initial_load"])


if __name__ == "__main__":
    unittest.main()
