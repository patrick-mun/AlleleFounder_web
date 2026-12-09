"""Tests de compatibilité du catalogue avec les runs historiques."""

import uuid

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase


class AnalysisCatalogMigrationTests(TransactionTestCase):
    migrate_from = [("analyses", "0001_initial")]
    migrate_to = [("analyses", "0004_resolved_analysis_plan")]

    def setUp(self) -> None:
        super().setUp()
        executor = MigrationExecutor(connection)
        executor.migrate(self.migrate_from)
        old_apps = executor.loader.project_state(self.migrate_from).apps

        user_model = old_apps.get_model("accounts", "User")
        organization_model = old_apps.get_model("accounts", "Organization")
        study_model = old_apps.get_model("studies", "Study")
        snapshot_model = old_apps.get_model("snapshots", "StudySnapshot")
        run_model = old_apps.get_model("analyses", "AnalysisRun")

        user = user_model.objects.create(email="catalog-migration@example.test")
        organization = organization_model.objects.create(
            name="Migration catalogue synthétique"
        )
        study = study_model.objects.create(
            organization_id=organization.pk,
            created_by_id=user.pk,
            code="MIGRATION-CATALOG",
            name="Migration catalogue",
            assembly="GRCh38",
        )
        snapshot = snapshot_model.objects.create(
            organization_id=organization.pk,
            study_id=study.pk,
            version=1,
            study_revision=1,
            status="APPROVED",
            validation_status="SIMULATED_VALID",
            review_digest="a" * 64,
            manifest_sha256="b" * 64,
            storage_prefix="migration/catalog/snapshot",
            compiler_version="historical-test/1",
            contract_version="1.0.0",
            created_by_id=user.pk,
            approved_by_id=user.pk,
            approved_at="2026-01-01T00:00:00Z",
        )
        run = run_model.objects.create(
            organization_id=organization.pk,
            study_id=study.pk,
            snapshot_id=snapshot.pk,
            initiated_by_id=user.pk,
            launch_token=uuid.uuid4(),
            configuration_sha256="c" * 64,
        )
        self.run_id = run.pk

    def tearDown(self) -> None:
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())
        super().tearDown()

    def test_forward_and_reverse_preserve_historical_run(self) -> None:
        executor = MigrationExecutor(connection)
        executor.migrate(self.migrate_to)
        migrated_apps = executor.loader.project_state(self.migrate_to).apps
        run_model = migrated_apps.get_model("analyses", "AnalysisRun")
        profile_model = migrated_apps.get_model("analyses", "AnalysisProfileVersion")
        reference_model = migrated_apps.get_model("analyses", "ReferenceAssetVersion")
        plan_model = migrated_apps.get_model("analyses", "ResolvedAnalysisPlan")

        self.assertTrue(run_model.objects.filter(pk=self.run_id).exists())
        self.assertFalse(profile_model.objects.exists())
        self.assertFalse(reference_model.objects.exists())
        self.assertFalse(plan_model.objects.exists())
        self.assertIsNone(run_model.objects.get(pk=self.run_id).resolved_plan_id)

        executor = MigrationExecutor(connection)
        executor.migrate(self.migrate_from)
        restored_apps = executor.loader.project_state(self.migrate_from).apps
        restored_run_model = restored_apps.get_model("analyses", "AnalysisRun")
        self.assertTrue(restored_run_model.objects.filter(pk=self.run_id).exists())
