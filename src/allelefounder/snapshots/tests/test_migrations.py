"""Tests de compatibilité des sources matérialisées avec les gels historiques."""

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase


class MaterializedSnapshotSourceMigrationTests(TransactionTestCase):
    migrate_from = [
        ("evidence", "0005_samplesourceassignment"),
        ("snapshots", "0001_initial"),
        ("studies", "0005_analytical_groups"),
    ]
    migrate_to = [
        ("evidence", "0006_source_qualification"),
        ("snapshots", "0002_materialized_sources"),
        ("studies", "0005_analytical_groups"),
    ]

    def setUp(self) -> None:
        super().setUp()
        executor = MigrationExecutor(connection)
        executor.migrate(self.migrate_from)
        old_apps = executor.loader.project_state(self.migrate_from).apps

        user_model = old_apps.get_model("accounts", "User")
        organization_model = old_apps.get_model("accounts", "Organization")
        study_model = old_apps.get_model("studies", "Study")
        family_model = old_apps.get_model("studies", "Family")
        individual_model = old_apps.get_model("studies", "Individual")
        source_model = old_apps.get_model("evidence", "SourceFile")
        snapshot_model = old_apps.get_model("snapshots", "StudySnapshot")
        snapshot_source_model = old_apps.get_model("snapshots", "SnapshotSource")

        user = user_model.objects.create(email="snapshot-migration@example.test")
        organization = organization_model.objects.create(
            name="Migration snapshot synthétique"
        )
        study = study_model.objects.create(
            organization_id=organization.pk,
            created_by_id=user.pk,
            code="MIGRATION-SNAPSHOT",
            name="Migration snapshot",
            assembly="GRCh38",
        )
        family = family_model.objects.create(study_id=study.pk, family_code="FAM-01")
        individual = individual_model.objects.create(
            study_id=study.pk,
            family_id=family.pk,
            individual_code="IND-01",
            sample_id="SAMPLE-01",
            group_label="GROUP-A",
        )
        source = source_model.objects.create(
            organization_id=organization.pk,
            study_id=study.pk,
            original_name="historical.txt",
            storage_key="migration/historical",
            sha256="a" * 64,
            size_bytes=42,
            status="VALIDATED",
            scan_status="SIMULATED_CLEAN",
            registered_by_id=user.pk,
        )
        snapshot = snapshot_model.objects.create(
            organization_id=organization.pk,
            study_id=study.pk,
            version=1,
            study_revision=1,
            status="APPROVED",
            review_digest="b" * 64,
            manifest_sha256="c" * 64,
            storage_prefix="migration/snapshot",
            compiler_version="historical-test/1",
            contract_version="1.0.0",
            created_by_id=user.pk,
            approved_by_id=user.pk,
            approved_at="2026-01-01T00:00:00Z",
        )
        historical = snapshot_source_model.objects.create(
            snapshot_id=snapshot.pk,
            individual_id=individual.pk,
            source_file_id=source.pk,
            internal_name="sources/FAM-01__IND-01.txt",
            sha256=source.sha256,
            size_bytes=source.size_bytes,
        )
        self.snapshot_id = snapshot.pk
        self.snapshot_source_id = historical.pk

    def tearDown(self) -> None:
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())
        super().tearDown()

    def test_forward_and_reverse_leave_historical_snapshot_unchanged(self) -> None:
        executor = MigrationExecutor(connection)
        executor.migrate(self.migrate_to)
        migrated_apps = executor.loader.project_state(self.migrate_to).apps
        snapshot_model = migrated_apps.get_model("snapshots", "StudySnapshot")
        source_model = migrated_apps.get_model("snapshots", "SnapshotSource")

        snapshot = snapshot_model.objects.get(pk=self.snapshot_id)
        source = source_model.objects.get(pk=self.snapshot_source_id)
        self.assertEqual(snapshot.status, "APPROVED")
        self.assertEqual(source.internal_name, "sources/FAM-01__IND-01.txt")
        self.assertIsNone(source.assignment_id)
        self.assertIsNone(source.sample_id)
        self.assertEqual(source.materialized_sha256, "")
        self.assertEqual(source.materialized_size_bytes, 0)

        executor = MigrationExecutor(connection)
        executor.migrate(self.migrate_from)
        restored_apps = executor.loader.project_state(self.migrate_from).apps
        restored_snapshot = restored_apps.get_model(
            "snapshots", "StudySnapshot"
        ).objects.get(pk=self.snapshot_id)
        restored_source = restored_apps.get_model(
            "snapshots", "SnapshotSource"
        ).objects.get(pk=self.snapshot_source_id)
        self.assertEqual(restored_snapshot.status, "APPROVED")
        self.assertEqual(restored_source.sha256, "a" * 64)
