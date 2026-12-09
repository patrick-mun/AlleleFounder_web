"""Tests de transition des rattachements de sources historiques."""

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase


class SampleSourceAssignmentMigrationTests(TransactionTestCase):
    migrate_from = [
        ("evidence", "0004_managed_source_uploads"),
        ("studies", "0004_sampleexternalidentifier"),
        ("snapshots", "0001_initial"),
    ]
    migrate_to = [
        ("evidence", "0005_samplesourceassignment"),
        ("studies", "0004_sampleexternalidentifier"),
        ("snapshots", "0001_initial"),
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
        sample_model = old_apps.get_model("studies", "BiologicalSample")
        source_model = old_apps.get_model("evidence", "SourceFile")
        link_model = old_apps.get_model("evidence", "IndividualSource")
        snapshot_model = old_apps.get_model("snapshots", "StudySnapshot")
        snapshot_source_model = old_apps.get_model("snapshots", "SnapshotSource")

        user = user_model.objects.create(email="migration-source@example.test")
        organization = organization_model.objects.create(name="Migration synthétique")
        study = study_model.objects.create(
            organization_id=organization.pk,
            created_by_id=user.pk,
            code="MIGRATION-SOURCE",
            name="Migration source",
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
        sample = sample_model.objects.create(
            organization_id=organization.pk,
            study_id=study.pk,
            individual_id=individual.pk,
            sample_id=individual.sample_id,
        )
        source = source_model.objects.create(
            organization_id=organization.pk,
            study_id=study.pk,
            original_name="historical.tsv",
            storage_key="migration/historical",
            sha256="a" * 64,
            size_bytes=42,
            status="VALIDATED",
            scan_status="SIMULATED_CLEAN",
            registered_by_id=user.pk,
        )
        link = link_model.objects.create(
            organization_id=organization.pk,
            study_id=study.pk,
            individual_id=individual.pk,
            source_file_id=source.pk,
            assignment_method="MANUAL",
            confirmed_by_id=user.pk,
        )
        snapshot = snapshot_model.objects.create(
            organization_id=organization.pk,
            study_id=study.pk,
            version=1,
            study_revision=1,
            review_digest="b" * 64,
            manifest_sha256="c" * 64,
            storage_prefix="migration/snapshot",
            compiler_version="historical-test/1",
            contract_version="1",
            created_by_id=user.pk,
        )
        snapshot_source = snapshot_source_model.objects.create(
            snapshot_id=snapshot.pk,
            individual_id=individual.pk,
            source_file_id=source.pk,
            internal_name="sources/FAM-01__IND-01.txt",
            sha256=source.sha256,
            size_bytes=source.size_bytes,
        )
        self.link_id = link.pk
        self.sample_id = sample.pk
        self.snapshot_source_id = snapshot_source.pk

    def tearDown(self) -> None:
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())
        super().tearDown()

    def test_forward_and_reverse_preserve_historical_objects(self) -> None:
        executor = MigrationExecutor(connection)
        executor.migrate(self.migrate_to)
        migrated_apps = executor.loader.project_state(self.migrate_to).apps
        assignment_model = migrated_apps.get_model("evidence", "SampleSourceAssignment")
        link_model = migrated_apps.get_model("evidence", "IndividualSource")
        snapshot_source_model = migrated_apps.get_model("snapshots", "SnapshotSource")

        assignment = assignment_model.objects.get(sample_id=self.sample_id)
        self.assertEqual(assignment.status, "CONFIRMED")
        self.assertEqual(assignment.assignment_method, "LEGACY_MIGRATION")
        self.assertTrue(assignment.is_active)
        self.assertTrue(link_model.objects.filter(pk=self.link_id).exists())
        self.assertTrue(
            snapshot_source_model.objects.filter(pk=self.snapshot_source_id).exists()
        )

        executor = MigrationExecutor(connection)
        executor.migrate(self.migrate_from)
        restored_apps = executor.loader.project_state(self.migrate_from).apps
        restored_link_model = restored_apps.get_model("evidence", "IndividualSource")
        restored_snapshot_source_model = restored_apps.get_model(
            "snapshots", "SnapshotSource"
        )
        self.assertTrue(restored_link_model.objects.filter(pk=self.link_id).exists())
        self.assertTrue(
            restored_snapshot_source_model.objects.filter(
                pk=self.snapshot_source_id
            ).exists()
        )
