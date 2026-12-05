"""
Copyright (c) 2026 DataSurface Inc. All Rights Reserved.
Proprietary Software - See LICENSE.txt for terms.

"""

from datasurface.dsl import (
    InfrastructureVendor, InfrastructureLocation, Ecosystem, CloudVendor, RuntimeDeclaration,
    GovernanceZoneDeclaration, TeamDeclaration
)
from datasurface.security import Credential, CredentialType
from datasurface.documentation import PlainTextDocumentation
from datasurface.repos import GitHubRepository
# For AWS deployment, the setup-walkthrough-aws skill changes this to: from rte_aws import createDemoRTE
from rte_demo import createDemoRTE
from teams.shop_team import createShopTeam

GIT_REPO_OWNER: str = "git_username"  # Change to your github username
GIT_REPO_NAME: str = "gitrepo_name"  # Change to your github repository name containing this project

# Medallion pilot source: the shop database that the bronze ShopDB datastore copies (see medallion/README.md).
# For AWS the setup-walkthrough-aws skill sets SOURCE_DB_HOST to the RDS endpoint (same instance as the merge database).
SOURCE_DB_HOST: str = "host.docker.internal"
SOURCE_DB_PORT: int = 5432
SOURCE_DB_NAME: str = "shop_db"
LOCATION: str = "MyCorp:USA/NY_1"


def createEcosystem() -> Ecosystem:
    """This is a small medallion model: a bronze ShopDB datastore, a silver OrdersChecked
    datastore written by the OrderQualityCheck DataTransformer (clean plus poison datasets), and a gold
    OrderReporting workspace. It is used to test the YellowDataPlatform. We are using a monorepo approach
    so all the model fragments use the same owning repository.
    """

    git: Credential = Credential("git", CredentialType.API_TOKEN)
    eRepo: GitHubRepository = GitHubRepository(f"{GIT_REPO_OWNER}/{GIT_REPO_NAME}", "main_edit", credential=git)

    live_repo: GitHubRepository = GitHubRepository(f"{GIT_REPO_OWNER}/{GIT_REPO_NAME}", "main", credential=git)

    ecosys: Ecosystem = Ecosystem(
        name="Demo",
        repo=eRepo,
        runtimeDecls=[
            RuntimeDeclaration("demo", GitHubRepository(f"{GIT_REPO_OWNER}/{GIT_REPO_NAME}", "demo_rte_edit", credential=git))
        ],
        infrastructure_vendors=[
            # Onsite data centers
            InfrastructureVendor(
                name="MyCorp",
                cloud_vendor=CloudVendor.PRIVATE,
                documentation=PlainTextDocumentation("Private company data centers - updated"),
                locations=[
                    InfrastructureLocation(
                        name="USA",
                        locations=[
                            InfrastructureLocation(name="NY_1")
                        ]
                    )
                ]
            )
        ],
        governance_zone_declarations=[GovernanceZoneDeclaration("medallion_gz", eRepo)],
        liveRepo=live_repo
    )
    # Define the demo RTE
    createDemoRTE(ecosys)

    # The medallion pilot: one governance zone with one team that owns bronze, silver and gold.
    zone = ecosys.getZoneOrThrow("medallion_gz")
    zone.add(TeamDeclaration("shop_team", eRepo))
    createShopTeam(zone, live_repo, SOURCE_DB_HOST, SOURCE_DB_PORT, SOURCE_DB_NAME, LOCATION)
    return ecosys
