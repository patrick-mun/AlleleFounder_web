"""Rend les tests des paquets `src` découvrables depuis la racine."""

from allelefounder.accounts.tests.test_models import UserManagerTests
from allelefounder.accounts.tests.test_services import (
    AccessRequestServiceTests,
    InvitationServiceTests,
    MembershipRoleServiceTests,
    MFAAdapterTests,
)
from allelefounder.accounts.tests.test_views import AccountViewTests
from allelefounder.analyses.tests.test_catalog import AnalysisCatalogTests
from allelefounder.analyses.tests.test_migrations import AnalysisCatalogMigrationTests
from allelefounder.analyses.tests.test_plans import ResolvedAnalysisPlanTests
from allelefounder.analyses.tests.test_reference_catalog import ReferenceCatalogTests
from allelefounder.analyses.tests.test_services import (
    AnalysisServiceTests,
    ConcurrentAnalysisLaunchTests,
)
from allelefounder.common.tests.test_logging import SafeJsonFormatterTests
from allelefounder.config.tests.test_environment import EnvironmentTests
from allelefounder.config.tests.test_health import HealthTests
from allelefounder.evidence.tests.test_inspection import EvidenceInspectionTests
from allelefounder.evidence.tests.test_migrations import (
    SampleSourceAssignmentMigrationTests,
)
from allelefounder.evidence.tests.test_services import EvidenceServiceTests
from allelefounder.evidence.tests.test_storage import EvidenceStorageTests
from allelefounder.evidence.tests.test_views import EvidenceViewTests
from allelefounder.guides.tests.test_views import GuideViewTests
from allelefounder.snapshots.tests.test_compiler import SnapshotCompilerTests
from allelefounder.snapshots.tests.test_services import SnapshotServiceTests
from allelefounder.studies.tests.test_models import StudyModelTests
from allelefounder.studies.tests.test_services import StudyServiceTests
from allelefounder.studies.tests.test_views import StudyViewTests

__all__ = [
    "AccessRequestServiceTests",
    "AnalysisCatalogMigrationTests",
    "AnalysisCatalogTests",
    "AnalysisServiceTests",
    "ConcurrentAnalysisLaunchTests",
    "EnvironmentTests",
    "HealthTests",
    "InvitationServiceTests",
    "MFAAdapterTests",
    "MembershipRoleServiceTests",
    "ReferenceCatalogTests",
    "ResolvedAnalysisPlanTests",
    "AccountViewTests",
    "SafeJsonFormatterTests",
    "UserManagerTests",
    "EvidenceServiceTests",
    "EvidenceInspectionTests",
    "SampleSourceAssignmentMigrationTests",
    "EvidenceStorageTests",
    "EvidenceViewTests",
    "GuideViewTests",
    "SnapshotCompilerTests",
    "SnapshotServiceTests",
    "StudyModelTests",
    "StudyServiceTests",
    "StudyViewTests",
]
