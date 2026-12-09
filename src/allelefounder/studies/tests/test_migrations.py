"""Tests de compatibilité des migrations du registre d'étude."""

from __future__ import annotations

import uuid

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase

from allelefounder.analyses.models import AnalysisRun
from allelefounder.evidence.models import IndividualSource, SourceFile
from allelefounder.snapshots.models import SnapshotSource, StudySnapshot


class BiologicalSampleMigrationTests(TransactionTestCase):
    """Vérifie le backfill sans réécriture des contrats historiques."""

    migrate_from = ("studies", "0002_targetvariant_internal_validation")
    migrate_to = ("studies", "0003_biological_samples_compatibility")

    def setUp(self) -> None:
        super().setUp()
        executor = MigrationExecutor(connection)
        executor.migrate([self.migrate_from])
        old_apps = executor.loader.project_state([self.migrate_from]).apps

        user_model = old_apps.get_model("accounts", "User")
        organization_model = old_apps.get_model("accounts", "Organization")
        study_model = old_apps.get_model("studies", "Study")
        family_model = old_apps.get_model("studies", "Family")
        individual_model = old_apps.get_model("studies", "Individual")

        user = user_model.objects.create(
            email="migration@example.test",
            password="!",
        )
        organization = organization_model.objects.create(name="Migration synthétique")
        study = study_model.objects.create(
            organization_id=organization.pk,
            created_by_id=user.pk,
            code="MIGRATION-01",
            name="Étude de migration",
            assembly="GRCh38",
        )
        family = family_model.objects.create(
            study_id=study.pk,
            family_code="FAM-MIGRATION",
        )
        individual = individual_model.objects.create(
            study_id=study.pk,
            family_id=family.pk,
            individual_code="IND-MIGRATION",
            sample_id="LAB-SAMPLE-42",
            group_label="GROUP-A",
        )
        source = SourceFile.objects.create(
            organization_id=organization.pk,
            study_id=study.pk,
            original_name="laboratoire-42.txt",
            storage_backend=SourceFile.StorageBackend.MANAGED_UPLOAD,
            storage_key="migration/source-42",
            sha256="a" * 64,
            size_bytes=42,
            declared_content_type="text/plain",
            detected_format=SourceFile.DetectedFormat.DELIMITED_TEXT,
            status=SourceFile.Status.VALIDATED,
            scan_status=SourceFile.ScanStatus.SIMULATED_CLEAN,
            registered_by_id=user.pk,
        )
        source_link = IndividualSource.objects.create(
            organization_id=organization.pk,
            study_id=study.pk,
            individual_id=individual.pk,
            source_file=source,
            assignment_method=IndividualSource.AssignmentMethod.MANUAL,
            confirmed_by_id=user.pk,
        )
        snapshot = StudySnapshot.objects.create(
            organization_id=organization.pk,
            study_id=study.pk,
            version=1,
            study_revision=1,
            review_digest="b" * 64,
            manifest_sha256="c" * 64,
            storage_prefix="migration/snapshot-1",
            compiler_version="historical-test/1",
            contract_version="1",
            created_by_id=user.pk,
        )
        snapshot_source = SnapshotSource.objects.create(
            snapshot=snapshot,
            individual_id=individual.pk,
            source_file=source,
            internal_name="FAM-MIGRATION_IND-MIGRATION.txt",
            sha256=source.sha256,
            size_bytes=source.size_bytes,
        )
        run = AnalysisRun.objects.create(
            organization_id=organization.pk,
            study_id=study.pk,
            snapshot=snapshot,
            initiated_by_id=user.pk,
            launch_token=uuid.uuid4(),
            configuration_sha256="d" * 64,
        )

        self.individual_id = individual.pk
        self.organization_id = organization.pk
        self.study_id = study.pk
        self.source_link_id = source_link.pk
        self.snapshot_id = snapshot.pk
        self.snapshot_source_id = snapshot_source.pk
        self.run_id = run.pk

    def tearDown(self) -> None:
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())
        super().tearDown()

    def test_forward_and_reverse_preserve_historical_contracts(self) -> None:
        executor = MigrationExecutor(connection)
        executor.migrate([self.migrate_to])
        migrated_apps = executor.loader.project_state([self.migrate_to]).apps
        sample_model = migrated_apps.get_model("studies", "BiologicalSample")
        individual_model = migrated_apps.get_model("studies", "Individual")

        sample = sample_model.objects.get(individual_id=self.individual_id)
        self.assertEqual(sample.organization_id, self.organization_id)
        self.assertEqual(sample.study_id, self.study_id)
        self.assertEqual(sample.sample_id, "LAB-SAMPLE-42")
        self.assertTrue(sample.is_primary)
        self.assertTrue(sample.is_active)
        self.assertEqual(
            individual_model.objects.get(pk=self.individual_id).sample_id,
            "LAB-SAMPLE-42",
        )
        self.assertTrue(
            IndividualSource.objects.filter(pk=self.source_link_id).exists()
        )
        self.assertTrue(StudySnapshot.objects.filter(pk=self.snapshot_id).exists())
        self.assertTrue(
            SnapshotSource.objects.filter(pk=self.snapshot_source_id).exists()
        )
        self.assertTrue(AnalysisRun.objects.filter(pk=self.run_id).exists())

        executor = MigrationExecutor(connection)
        executor.migrate([self.migrate_from])
        restored_apps = executor.loader.project_state([self.migrate_from]).apps
        restored_individual_model = restored_apps.get_model("studies", "Individual")

        self.assertEqual(
            restored_individual_model.objects.get(pk=self.individual_id).sample_id,
            "LAB-SAMPLE-42",
        )
        self.assertTrue(
            IndividualSource.objects.filter(pk=self.source_link_id).exists()
        )
        self.assertTrue(StudySnapshot.objects.filter(pk=self.snapshot_id).exists())
        self.assertTrue(AnalysisRun.objects.filter(pk=self.run_id).exists())


class AnalyticalGroupMigrationTests(TransactionTestCase):
    """Vérifie que le registre n'infère aucun rôle depuis les données historiques."""

    migrate_from = ("studies", "0004_sampleexternalidentifier")
    migrate_to = ("studies", "0005_analytical_groups")

    def setUp(self) -> None:
        super().setUp()
        executor = MigrationExecutor(connection)
        executor.migrate([self.migrate_from])
        old_apps = executor.loader.project_state([self.migrate_from]).apps
        user_model = old_apps.get_model("accounts", "User")
        organization_model = old_apps.get_model("accounts", "Organization")
        study_model = old_apps.get_model("studies", "Study")
        family_model = old_apps.get_model("studies", "Family")
        individual_model = old_apps.get_model("studies", "Individual")

        user = user_model.objects.create(
            email="groups-migration@example.test", password="!"
        )
        organization = organization_model.objects.create(name="Migration groupes")
        study = study_model.objects.create(
            organization_id=organization.pk,
            created_by_id=user.pk,
            code="MIGRATION-GROUPS",
            name="Étude historique",
            assembly="GRCh38",
        )
        family = family_model.objects.create(
            study_id=study.pk,
            family_code="FAM-HISTORICAL",
        )
        individual = individual_model.objects.create(
            study_id=study.pk,
            family_id=family.pk,
            individual_code="IND-HISTORICAL",
            sample_id="SAMPLE-HISTORICAL",
            group_label="CONTROL-LIKE-LABEL",
            clinical_status="UNAFFECTED",
        )
        snapshot = StudySnapshot.objects.create(
            organization_id=organization.pk,
            study_id=study.pk,
            version=1,
            study_revision=1,
            review_digest="e" * 64,
            manifest_sha256="f" * 64,
            storage_prefix="migration/groups-snapshot",
            compiler_version="historical-test/1",
            contract_version="1",
            created_by_id=user.pk,
        )
        self.individual_id = individual.pk
        self.snapshot_id = snapshot.pk

    def tearDown(self) -> None:
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())
        super().tearDown()

    def test_forward_and_reverse_preserve_history_without_role_inference(self) -> None:
        executor = MigrationExecutor(connection)
        executor.migrate([self.migrate_to])
        migrated_apps = executor.loader.project_state([self.migrate_to]).apps
        group_model = migrated_apps.get_model("studies", "AnalyticalGroup")
        individual_model = migrated_apps.get_model("studies", "Individual")

        self.assertFalse(group_model.objects.exists())
        individual = individual_model.objects.get(pk=self.individual_id)
        self.assertEqual(individual.group_label, "CONTROL-LIKE-LABEL")
        self.assertEqual(individual.clinical_status, "UNAFFECTED")
        self.assertTrue(StudySnapshot.objects.filter(pk=self.snapshot_id).exists())

        executor = MigrationExecutor(connection)
        executor.migrate([self.migrate_from])
        restored_apps = executor.loader.project_state([self.migrate_from]).apps
        restored_individual_model = restored_apps.get_model("studies", "Individual")

        self.assertEqual(
            restored_individual_model.objects.get(pk=self.individual_id).group_label,
            "CONTROL-LIKE-LABEL",
        )
        self.assertTrue(StudySnapshot.objects.filter(pk=self.snapshot_id).exists())
