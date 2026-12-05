"""
Copyright (c) 2026 DataSurface Inc. All Rights Reserved.
Proprietary Software - See LICENSE.txt for terms.

Medallion pilot model: the shop team (adapted from the DataSurface Pilot Guide sample).

  bronze  ShopDB                  customers and orders copied as-is from the shop's PostgreSQL database
  silver  OrdersChecked           clean orders, and poison rows (one per failed rule, with a reason),
                                  written by the OrderQualityCheck DataTransformer
  gold    OrderReporting          reporting views on clean orders and customers
  quality OrderQualityMonitor     data steward view on the rejected orders (not part of gold)

Credentials, by Kubernetes Secret name (values are never in the model):
  shop-source   reads the shop database (bronze ingestion job only)
  shop-dt       runs the OrderQualityCheck DataTransformer; it is a separate login from the merge credential
The PSP's merge credential (postgres-demo-merge) is declared in the rte_*.py file and is never given to the
DataTransformer. Consumer logins for the gold views are database roles managed by the administrator
(medallion/sql/40_grant_consumers.sql); they are not DataSurface credentials.
"""

from datetime import timedelta

from datasurface.codeartifact import PythonRepoCodeArtifact
from datasurface.containers import HostPortPair, PostgresDatabase, SQLSnapshotIngestion
from datasurface.documentation import PlainTextDocumentation
from datasurface.dsl import (
    ConsumerRetentionRequirements, DataLatency, DataMilestoningStrategy, DataPlatformManagedDataContainer,
    Dataset, DatasetGroup, DatasetSink, Datastore, DataTransformer, DataTransformerOutputMode, EnvironmentMap,
    EnvRefDataContainer, GovernanceZone, IngestionConsistencyType, ProductionStatus, Workspace,
    WorkspacePlatformConfig
)
from datasurface.keys import LocationKey
from datasurface.policy import SimpleDC, SimpleDCTypes
from datasurface.repos import (
    EnvRefReleaseSelector, GitHubRepository, ReleaseType, VersionedRepository, VersionPatternReleaseSelector,
    VersionPatterns
)
from datasurface.schema import DDLColumn, DDLTable, NullableStatus, PrimaryKeyStatus
from datasurface.security import Credential, CredentialType
from datasurface.triggers import CronTrigger
from datasurface.types import BigInt, Date, Decimal, TimeZone, Timestamp, VarChar

PUB = SimpleDC(SimpleDCTypes.PUB, "public")
PII = SimpleDC(SimpleDCTypes.PC3, "pii")

NOT_NULL = NullableStatus.NOT_NULLABLE
PK = PrimaryKeyStatus.PK

# Names that the runtime, the grants SQL and the checks SQL rely on.
SOURCE_CONTAINER_KEY: str = "shop_db"
SOURCE_CREDENTIAL: str = "shop-source"
DT_CREDENTIAL: str = "shop-dt"
DT_RELEASE_KEY: str = "ordersQualityRev"
DT_MODULE: str = "dt.orders_quality"
RTE_NAME: str = "demo"


def history() -> WorkspacePlatformConfig:
    """Keep the current rows and the full history (SCD4)."""
    return WorkspacePlatformConfig(
        hist=ConsumerRetentionRequirements(r=DataMilestoningStrategy.SCD4, latency=DataLatency.MINUTES, regulator=None)
    )


def bronze() -> Datastore:
    """Bronze: copy the shop database as it is, every 5 minutes. No rows are checked or changed here."""
    return Datastore(
        "ShopDB",
        documentation=PlainTextDocumentation("Customers and orders from the shop's PostgreSQL database"),
        capture_metadata=SQLSnapshotIngestion(
            EnvRefDataContainer(SOURCE_CONTAINER_KEY),
            CronTrigger("Every 5 minutes", "*/5 * * * *"),
            IngestionConsistencyType.MULTI_DATASET,
            Credential(SOURCE_CREDENTIAL, CredentialType.USER_PASSWORD),
            timedelta(minutes=30),
            defaultSourceTimeZone=TimeZone("UTC"),
        ),
        datasets=[
            Dataset("customers", schema=DDLTable(columns=[
                DDLColumn("id", VarChar(20), nullable=NOT_NULL, primary_key=PK, classifications=[PUB]),
                DDLColumn("name", VarChar(100), nullable=NOT_NULL, classifications=[PII]),
                DDLColumn("email", VarChar(120), classifications=[PII]),
                DDLColumn("country", VarChar(2), classifications=[PUB]),
            ])),
            # Bronze keeps the source as it is, so the columns that the checks look at are nullable.
            Dataset("orders", schema=DDLTable(columns=[
                DDLColumn("id", VarChar(20), nullable=NOT_NULL, primary_key=PK, classifications=[PUB]),
                DDLColumn("customer_id", VarChar(20), classifications=[PUB]),
                DDLColumn("order_date", Date(), classifications=[PUB]),
                DDLColumn("amount", Decimal(12, 2), classifications=[PUB]),
                DDLColumn("currency", VarChar(10), classifications=[PUB]),
                DDLColumn("status", VarChar(20), classifications=[PUB]),
            ])),
        ]
    )


def silverStore() -> Datastore:
    """Silver: the DataTransformer's output. Clean and poison are exact complements of the input."""
    return Datastore(
        "OrdersChecked",
        documentation=PlainTextDocumentation("Orders split into clean rows and rejected rows with reasons"),
        datasets=[
            Dataset("clean", schema=DDLTable(columns=[
                DDLColumn("id", VarChar(20), nullable=NOT_NULL, primary_key=PK, classifications=[PUB]),
                DDLColumn("customer_id", VarChar(20), nullable=NOT_NULL, classifications=[PUB]),
                DDLColumn("order_date", Date(), nullable=NOT_NULL, classifications=[PUB]),
                DDLColumn("amount", Decimal(12, 2), nullable=NOT_NULL, classifications=[PUB]),
                DDLColumn("currency", VarChar(10), nullable=NOT_NULL, classifications=[PUB]),
                DDLColumn("status", VarChar(20), classifications=[PUB]),
                DDLColumn("dt_batch_id", BigInt(), nullable=NOT_NULL, classifications=[PUB]),
            ])),
            # One row for each rule that an input row fails. The key is the input row number plus the rule,
            # so it does not depend on the source key: a row with a missing or repeated source key still
            # gets its own poison row.
            Dataset("poison", schema=DDLTable(columns=[
                DDLColumn("source_row_number", BigInt(), nullable=NOT_NULL, primary_key=PK, classifications=[PUB]),
                DDLColumn("rule_id", VarChar(50), nullable=NOT_NULL, primary_key=PK, classifications=[PUB]),
                DDLColumn("source_datastore", VarChar(255), nullable=NOT_NULL, classifications=[PUB]),
                DDLColumn("source_dataset", VarChar(255), nullable=NOT_NULL, classifications=[PUB]),
                DDLColumn("source_key_hash", VarChar(32), classifications=[PUB]),
                DDLColumn("source_id", VarChar(20), classifications=[PUB]),
                DDLColumn("reason_code", VarChar(50), nullable=NOT_NULL, classifications=[PUB]),
                DDLColumn("reason_detail", VarChar(500), classifications=[PUB]),
                DDLColumn("source_batch_in", BigInt(), classifications=[PUB]),
                DDLColumn("dt_batch_id", BigInt(), classifications=[PUB]),
                DDLColumn("detected_at", Timestamp(), nullable=NOT_NULL, classifications=[PUB]),
            ])),
        ]
    )


def createShopTeam(zone: GovernanceZone, liveRepo: GitHubRepository, sourceHost: str, sourcePort: int,
                   sourceDatabase: str, location: str) -> None:
    """Add the shop team's medallion model to the zone.

    liveRepo is the repository (branch main, with the git credential) that the DataTransformer code is read from.
    sourceHost, sourcePort and sourceDatabase locate the shop's source database for the runtime environment.
    """
    team = zone.getTeamOrThrow("shop_team")
    team.add(
        # Where the shop database is in the "demo" runtime environment, and which release of the
        # DataTransformer code runs: the same stable vN.N.N-demo tags as the runtime environment itself.
        EnvironmentMap(
            RTE_NAME,
            dataContainers={
                frozenset([SOURCE_CONTAINER_KEY]): PostgresDatabase(
                    "ShopSourceDB",
                    hostPort=HostPortPair(sourceHost, sourcePort),
                    locations={LocationKey(location)},
                    productionStatus=ProductionStatus.NOT_PRODUCTION,
                    databaseName=sourceDatabase
                )
            },
            dtReleaseSelectors={
                DT_RELEASE_KEY: VersionPatternReleaseSelector(VersionPatterns.VN_N_N + "-demo", ReleaseType.STABLE_ONLY)
            },
            dtDockerImages=dict()
        ),
        bronze(),

        # Silver: the quality check. Its code is dt/orders_quality.py in this repository.
        Workspace(
            "OrderQualityCheck",
            DataPlatformManagedDataContainer("OrderQualityCheck container"),
            PlainTextDocumentation("Checks raw orders and writes clean and poison datasets"),
            DatasetGroup("Inputs", sinks=[DatasetSink("ShopDB", "orders"), DatasetSink("ShopDB", "customers")],
                         platform_chooser=history()),
            DataTransformer(
                name="OrderQualityCheck",
                code=PythonRepoCodeArtifact(
                    VersionedRepository(liveRepo, EnvRefReleaseSelector(DT_RELEASE_KEY)),
                    moduleName=DT_MODULE
                ),
                runAsCredential=Credential(DT_CREDENTIAL, CredentialType.USER_PASSWORD),
                trigger=CronTrigger("Every 5 minutes", "*/5 * * * *"),
                outputMode=DataTransformerOutputMode.SNAPSHOT,
                store=silverStore()
            )
        ),

        # Gold: reporting reads only rows that passed every rule.
        Workspace(
            "OrderReporting",
            DataPlatformManagedDataContainer("OrderReporting container"),
            PlainTextDocumentation("Reporting on clean orders"),
            DatasetGroup("Clean", sinks=[
                DatasetSink("OrdersChecked", "clean", liveViewAlias="orders_live", fullViewAlias="orders_full"),
                DatasetSink("ShopDB", "customers", liveViewAlias="customers_live", fullViewAlias="customers_full"),
            ], platform_chooser=history())
        ),

        # Quality monitoring, not gold: data stewards watch the rejected rows and fix them at the source.
        Workspace(
            "OrderQualityMonitor",
            DataPlatformManagedDataContainer("OrderQualityMonitor container"),
            PlainTextDocumentation("Rejected orders with the reason for each"),
            DatasetGroup("Poison", sinks=[
                DatasetSink("OrdersChecked", "poison", liveViewAlias="rejected_orders_live",
                            fullViewAlias="rejected_orders_full"),
            ], platform_chooser=history())
        )
    )
