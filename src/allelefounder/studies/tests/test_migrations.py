"""Tests de compatibilité des migrations du registre d'étude."""

from __future__ import annotations

import uuid
from datetime import timedelta

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase
from django.utils import timezone

from allelefounder.evidence.models import IndividualSource, SourceFile
from allelefounder.snapshots.models import StudySnapshot


def _applied_apps(executor: MigrationExecutor):
    """Retourne le registre historique correspondant au schéma réellement appliqué."""
    applied_nodes = list(executor.recorder.applied_migrations())
    return executor.loader.project_state(applied_nodes).apps


class BiologicalSampleMigrationTests(TransactionTestCase):
    """Vérifie le backfill sans réécriture des contrats historiques."""

    migrate_from = ("studies", "0002_targetvariant_internal_validation")
    migrate_to = ("studies", "0003_biological_samples_compatibility")

    def setUp(self) -> None:
        super().setUp()
        executor = MigrationExecutor(connection)
        executor.migrate([self.migrate_from])
        old_apps = _applied_apps(executor)

        user_model = old_apps.get_model("accounts", "User")
        organization_model = old_apps.get_model("accounts", "Organization")
        study_model = old_apps.get_model("studies", "Study")
        family_model = old_apps.get_model("studies", "Family")
        individual_model = old_apps.get_model("studies", "Individual")
        source_file_model = old_apps.get_model("evidence", "SourceFile")
        individual_source_model = old_apps.get_model("evidence", "IndividualSource")
        snapshot_model = old_apps.get_model("snapshots", "StudySnapshot")
        snapshot_source_model = old_apps.get_model("snapshots", "SnapshotSource")
        analysis_run_model = old_apps.get_model("analyses", "AnalysisRun")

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
        source = source_file_model.objects.create(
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
        source_link = individual_source_model.objects.create(
            organization_id=organization.pk,
            study_id=study.pk,
            individual_id=individual.pk,
            source_file=source,
            assignment_method=IndividualSource.AssignmentMethod.MANUAL,
            confirmed_by_id=user.pk,
        )
        snapshot = snapshot_model.objects.create(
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
        snapshot_source = snapshot_source_model.objects.create(
            snapshot=snapshot,
            individual_id=individual.pk,
            source_file=source,
            internal_name="FAM-MIGRATION_IND-MIGRATION.txt",
            sha256=source.sha256,
            size_bytes=source.size_bytes,
        )
        run = analysis_run_model.objects.create(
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
        migrated_apps = _applied_apps(executor)
        sample_model = migrated_apps.get_model("studies", "BiologicalSample")
        individual_model = migrated_apps.get_model("studies", "Individual")
        individual_source_model = migrated_apps.get_model(
            "evidence", "IndividualSource"
        )
        snapshot_model = migrated_apps.get_model("snapshots", "StudySnapshot")
        snapshot_source_model = migrated_apps.get_model("snapshots", "SnapshotSource")
        analysis_run_model = migrated_apps.get_model("analyses", "AnalysisRun")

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
            individual_source_model.objects.filter(pk=self.source_link_id).exists()
        )
        self.assertTrue(snapshot_model.objects.filter(pk=self.snapshot_id).exists())
        self.assertTrue(
            snapshot_source_model.objects.filter(pk=self.snapshot_source_id).exists()
        )
        self.assertTrue(analysis_run_model.objects.filter(pk=self.run_id).exists())

        executor = MigrationExecutor(connection)
        executor.migrate([self.migrate_from])
        restored_apps = _applied_apps(executor)
        restored_individual_model = restored_apps.get_model("studies", "Individual")
        restored_source_link_model = restored_apps.get_model(
            "evidence", "IndividualSource"
        )
        restored_snapshot_model = restored_apps.get_model("snapshots", "StudySnapshot")
        restored_run_model = restored_apps.get_model("analyses", "AnalysisRun")

        self.assertEqual(
            restored_individual_model.objects.get(pk=self.individual_id).sample_id,
            "LAB-SAMPLE-42",
        )
        self.assertTrue(
            restored_source_link_model.objects.filter(pk=self.source_link_id).exists()
        )
        self.assertTrue(
            restored_snapshot_model.objects.filter(pk=self.snapshot_id).exists()
        )
        self.assertTrue(restored_run_model.objects.filter(pk=self.run_id).exists())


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


class BibliographyDiscoverySourcesMigrationTests(TransactionTestCase):
    """Vérifie le backfill de provenance sans réécrire la référence."""

    migrate_from = ("studies", "0008_clinicalresearchtask_reference_abstract")
    migrate_to = ("studies", "0009_bibliography_discovery_sources")

    def setUp(self) -> None:
        super().setUp()
        executor = MigrationExecutor(connection)
        executor.migrate([self.migrate_from])
        old_apps = executor.loader.project_state([self.migrate_from]).apps
        user_model = old_apps.get_model("accounts", "User")
        organization_model = old_apps.get_model("accounts", "Organization")
        study_model = old_apps.get_model("studies", "Study")
        context_model = old_apps.get_model("studies", "StudyClinicalContext")
        reference_model = old_apps.get_model("studies", "StudyBibliographyReference")

        user = user_model.objects.create(
            email="bibliography-migration@example.test",
            password="!",
        )
        organization = organization_model.objects.create(
            name="Migration bibliographique"
        )
        study = study_model.objects.create(
            organization_id=organization.pk,
            created_by_id=user.pk,
            code="MIGRATION-BIBLIOGRAPHY",
            name="Bibliographie historique",
            assembly="GRCh38",
        )
        context = context_model.objects.create(
            organization_id=organization.pk,
            study_id=study.pk,
            syndrome_name="Syndrome synthétique",
            gene_symbol="GENE1",
            updated_by_id=user.pk,
        )
        reference = reference_model.objects.create(
            organization_id=organization.pk,
            study_id=study.pk,
            clinical_context_id=context.pk,
            provider="EUROPE_PMC",
            provider_identifier="PMC1234567",
            title="Publication synthétique",
            authors="Martin et al.",
            publication_year=2026,
            pmid="12345678",
            pmcid="PMC1234567",
            full_text_url="https://europepmc.org/articles/PMC1234567",
        )
        self.reference_id = reference.pk

    def tearDown(self) -> None:
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())
        super().tearDown()

    def test_forward_and_reverse_preserve_reference_and_provider(self) -> None:
        executor = MigrationExecutor(connection)
        executor.migrate([self.migrate_to])
        migrated_apps = executor.loader.project_state([self.migrate_to]).apps
        reference_model = migrated_apps.get_model(
            "studies", "StudyBibliographyReference"
        )
        reference = reference_model.objects.get(pk=self.reference_id)

        self.assertEqual(reference.provider, "EUROPE_PMC")
        self.assertEqual(reference.discovery_sources, ["EUROPE_PMC"])
        self.assertEqual(reference.pmcid, "PMC1234567")

        executor = MigrationExecutor(connection)
        executor.migrate([self.migrate_from])
        restored_apps = executor.loader.project_state([self.migrate_from]).apps
        restored_reference_model = restored_apps.get_model(
            "studies", "StudyBibliographyReference"
        )
        restored = restored_reference_model.objects.get(pk=self.reference_id)
        self.assertEqual(restored.provider, "EUROPE_PMC")
        self.assertEqual(restored.pmcid, "PMC1234567")


class BibliographyDismissalMigrationTests(TransactionTestCase):
    """Vérifie que l’état d’exclusion est ajouté sans altérer les références."""

    migrate_from = ("studies", "0009_bibliography_discovery_sources")
    migrate_to = ("studies", "0010_bibliography_reference_dismissal")

    def setUp(self) -> None:
        super().setUp()
        executor = MigrationExecutor(connection)
        executor.migrate([self.migrate_from])
        old_apps = executor.loader.project_state([self.migrate_from]).apps
        user_model = old_apps.get_model("accounts", "User")
        organization_model = old_apps.get_model("accounts", "Organization")
        study_model = old_apps.get_model("studies", "Study")
        context_model = old_apps.get_model("studies", "StudyClinicalContext")
        reference_model = old_apps.get_model("studies", "StudyBibliographyReference")

        user = user_model.objects.create(
            email="bibliography-dismissal@example.test",
            password="!",
        )
        organization = organization_model.objects.create(
            name="Migration exclusion bibliographique"
        )
        study = study_model.objects.create(
            organization_id=organization.pk,
            created_by_id=user.pk,
            code="MIGRATION-DISMISSAL",
            name="Référence historique",
            assembly="GRCh38",
        )
        context = context_model.objects.create(
            organization_id=organization.pk,
            study_id=study.pk,
            syndrome_name="Syndrome synthétique",
            gene_symbol="GENE1",
            updated_by_id=user.pk,
        )
        reference = reference_model.objects.create(
            organization_id=organization.pk,
            study_id=study.pk,
            clinical_context_id=context.pk,
            provider="PUBMED",
            provider_identifier="12345678",
            title="Publication historique synthétique",
            authors="Martin et al.",
            publication_year=2026,
            pmid="12345678",
            pmcid="PMC1234567",
            full_text_url="https://pmc.ncbi.nlm.nih.gov/articles/PMC1234567/",
        )
        self.reference_id = reference.pk

    def tearDown(self) -> None:
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())
        super().tearDown()

    def test_forward_and_reverse_preserve_visible_reference(self) -> None:
        executor = MigrationExecutor(connection)
        executor.migrate([self.migrate_to])
        migrated_apps = executor.loader.project_state([self.migrate_to]).apps
        reference_model = migrated_apps.get_model(
            "studies", "StudyBibliographyReference"
        )
        reference = reference_model.objects.get(pk=self.reference_id)

        self.assertFalse(reference.is_dismissed)
        self.assertIsNone(reference.dismissed_by_id)
        self.assertIsNone(reference.dismissed_at)
        self.assertEqual(reference.pmcid, "PMC1234567")

        executor = MigrationExecutor(connection)
        executor.migrate([self.migrate_from])
        restored_apps = executor.loader.project_state([self.migrate_from]).apps
        restored_reference_model = restored_apps.get_model(
            "studies", "StudyBibliographyReference"
        )
        restored = restored_reference_model.objects.get(pk=self.reference_id)
        self.assertEqual(restored.provider, "PUBMED")
        self.assertEqual(restored.pmcid, "PMC1234567")


class SynthesisCitationOrderMigrationTests(TransactionTestCase):
    """Vérifie l’ajout réversible de l’ordre des citations Vancouver."""

    migrate_from = ("studies", "0013_structured_clinical_synthesis")
    migrate_to = ("studies", "0014_studyclinicalcontext_synthesis_citation_order")

    def setUp(self) -> None:
        super().setUp()
        executor = MigrationExecutor(connection)
        executor.migrate([self.migrate_from])
        old_apps = executor.loader.project_state([self.migrate_from]).apps
        user_model = old_apps.get_model("accounts", "User")
        organization_model = old_apps.get_model("accounts", "Organization")
        study_model = old_apps.get_model("studies", "Study")
        context_model = old_apps.get_model("studies", "StudyClinicalContext")

        user = user_model.objects.create(
            email="citation-migration@example.test",
            password="!",
        )
        organization = organization_model.objects.create(
            name="Migration citations synthétique"
        )
        study = study_model.objects.create(
            organization_id=organization.pk,
            created_by_id=user.pk,
            code="MIGRATION-CITATIONS",
            name="Citations historiques",
            assembly="GRCh38",
        )
        context = context_model.objects.create(
            organization_id=organization.pk,
            study_id=study.pk,
            syndrome_name="Syndrome synthétique",
            gene_symbol="GENE1",
            updated_by_id=user.pk,
        )
        self.context_id = context.pk

    def tearDown(self) -> None:
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())
        super().tearDown()

    def test_forward_and_reverse_preserve_the_clinical_context(self) -> None:
        executor = MigrationExecutor(connection)
        executor.migrate([self.migrate_to])
        migrated_apps = executor.loader.project_state([self.migrate_to]).apps
        context_model = migrated_apps.get_model("studies", "StudyClinicalContext")

        context = context_model.objects.get(pk=self.context_id)
        self.assertEqual(context.synthesis_citation_order, [])
        context.synthesis_citation_order = ["PMC1234567"]
        context.save(update_fields=("synthesis_citation_order",))

        executor = MigrationExecutor(connection)
        executor.migrate([self.migrate_from])
        restored_apps = executor.loader.project_state([self.migrate_from]).apps
        restored_context_model = restored_apps.get_model(
            "studies", "StudyClinicalContext"
        )
        self.assertTrue(
            restored_context_model.objects.filter(pk=self.context_id).exists()
        )


class SynthesisVancouverBackfillMigrationTests(TransactionTestCase):
    """Vérifie la normalisation des brouillons sans réécrire les textes validés."""

    migrate_from = ("studies", "0014_studyclinicalcontext_synthesis_citation_order")
    migrate_to = ("studies", "0015_backfill_synthesis_vancouver_citations")

    def setUp(self) -> None:
        super().setUp()
        executor = MigrationExecutor(connection)
        executor.migrate([self.migrate_from])
        old_apps = executor.loader.project_state([self.migrate_from]).apps
        user_model = old_apps.get_model("accounts", "User")
        organization_model = old_apps.get_model("accounts", "Organization")
        study_model = old_apps.get_model("studies", "Study")
        context_model = old_apps.get_model("studies", "StudyClinicalContext")
        reference_model = old_apps.get_model("studies", "StudyBibliographyReference")

        user = user_model.objects.create(
            email="vancouver-backfill@example.test",
            password="!",
        )
        organization = organization_model.objects.create(
            name="Migration Vancouver synthétique"
        )
        draft_study = study_model.objects.create(
            organization_id=organization.pk,
            created_by_id=user.pk,
            code="MIGRATION-VANCOUVER",
            name="Citations à normaliser",
            assembly="GRCh38",
        )
        draft_context = context_model.objects.create(
            organization_id=organization.pk,
            study_id=draft_study.pk,
            syndrome_name="Syndrome synthétique",
            gene_symbol="GENE1",
            clinical_description=(
                "Résultat synthétique (PMC7654321; PMC1234567). "
                "Confirmation (PMCID: PMC7654321)."
            ),
            status="DRAFT",
            updated_by_id=user.pk,
        )
        self.draft_context_id = draft_context.pk
        for sort_order, pmcid in enumerate(("PMC1234567", "PMC7654321")):
            reference_model.objects.create(
                organization_id=organization.pk,
                study_id=draft_study.pk,
                clinical_context_id=draft_context.pk,
                provider="NCBI_PMC",
                provider_identifier=pmcid,
                title=f"Publication synthétique {sort_order}",
                authors="Auteur synthétique",
                publication_year=2026,
                pmid=str(10000000 + sort_order),
                pmcid=pmcid,
                full_text_url=f"https://example.test/{pmcid}",
                verification_status="VERIFIED",
                access_status="OPEN",
                publication_status="CURRENT",
                is_selected=True,
                sort_order=sort_order,
            )

        validated_study = study_model.objects.create(
            organization_id=organization.pk,
            created_by_id=user.pk,
            code="MIGRATION-VALIDATED",
            name="Citations humaines validées",
            assembly="GRCh38",
        )
        validated_context = context_model.objects.create(
            organization_id=organization.pk,
            study_id=validated_study.pk,
            syndrome_name="Syndrome synthétique validé",
            gene_symbol="GENE2",
            clinical_description="Texte validé (PMCID: PMC9999999).",
            status="VALIDATED",
            updated_by_id=user.pk,
        )
        self.validated_context_id = validated_context.pk

    def tearDown(self) -> None:
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())
        super().tearDown()

    def test_forward_normalizes_only_the_draft(self) -> None:
        executor = MigrationExecutor(connection)
        executor.migrate([self.migrate_to])
        migrated_apps = executor.loader.project_state([self.migrate_to]).apps
        context_model = migrated_apps.get_model("studies", "StudyClinicalContext")

        draft_context = context_model.objects.get(pk=self.draft_context_id)
        self.assertEqual(
            draft_context.clinical_description,
            "Résultat synthétique [1,2]. Confirmation [1].",
        )
        self.assertEqual(
            draft_context.synthesis_citation_order,
            ["PMC7654321", "PMC1234567"],
        )

        validated_context = context_model.objects.get(pk=self.validated_context_id)
        self.assertEqual(
            validated_context.clinical_description,
            "Texte validé (PMCID: PMC9999999).",
        )
        self.assertEqual(validated_context.synthesis_citation_order, [])

        executor = MigrationExecutor(connection)
        executor.migrate([self.migrate_from])
        restored_apps = executor.loader.project_state([self.migrate_from]).apps
        restored_context_model = restored_apps.get_model(
            "studies", "StudyClinicalContext"
        )
        restored_draft = restored_context_model.objects.get(pk=self.draft_context_id)
        self.assertEqual(
            restored_draft.synthesis_citation_order,
            ["PMC7654321", "PMC1234567"],
        )


class BibliographyCurrentCorpusMigrationTests(TransactionTestCase):
    """Vérifie l’ajout réversible de l’état du corpus bibliographique courant."""

    migrate_from = ("studies", "0015_backfill_synthesis_vancouver_citations")
    migrate_to = ("studies", "0016_bibliography_current_corpus")

    def setUp(self) -> None:
        super().setUp()
        executor = MigrationExecutor(connection)
        executor.migrate([self.migrate_from])
        old_apps = executor.loader.project_state([self.migrate_from]).apps
        user_model = old_apps.get_model("accounts", "User")
        organization_model = old_apps.get_model("accounts", "Organization")
        study_model = old_apps.get_model("studies", "Study")
        context_model = old_apps.get_model("studies", "StudyClinicalContext")
        reference_model = old_apps.get_model("studies", "StudyBibliographyReference")
        task_model = old_apps.get_model("studies", "ClinicalResearchTask")

        user = user_model.objects.create(
            email="corpus-migration@example.test",
            password="!",
        )
        organization = organization_model.objects.create(
            name="Migration corpus synthétique"
        )
        study = study_model.objects.create(
            organization_id=organization.pk,
            created_by_id=user.pk,
            code="MIGRATION-CORPUS",
            name="Corpus historique",
            assembly="GRCh38",
        )
        context = context_model.objects.create(
            organization_id=organization.pk,
            study_id=study.pk,
            syndrome_name="Syndrome synthétique",
            gene_symbol="GENE1",
            updated_by_id=user.pk,
        )
        reference = reference_model.objects.create(
            organization_id=organization.pk,
            study_id=study.pk,
            clinical_context_id=context.pk,
            provider="NCBI_PMC",
            provider_identifier="PMC1234567",
            title="Publication synthétique",
            authors="Auteur synthétique",
            publication_year=2026,
            pmid="12345678",
            pmcid="PMC1234567",
            full_text_url="https://pmc.ncbi.nlm.nih.gov/articles/PMC1234567/",
        )
        self.reference_id = reference.pk
        started_at = timezone.now()
        current_reference = reference_model.objects.create(
            organization_id=organization.pk,
            study_id=study.pk,
            clinical_context_id=context.pk,
            provider="NCBI_PMC",
            provider_identifier="PMC7654321",
            title="Publication du corpus courant",
            authors="Auteur synthétique",
            publication_year=2026,
            pmid="87654321",
            pmcid="PMC7654321",
            full_text_url="https://pmc.ncbi.nlm.nih.gov/articles/PMC7654321/",
            identity_checked_at=started_at + timedelta(seconds=10),
        )
        self.current_reference_id = current_reference.pk
        task_model.objects.create(
            organization_id=organization.pk,
            study_id=study.pk,
            clinical_context_id=context.pk,
            requested_by_id=user.pk,
            action="SEARCH_SOURCES",
            status="SUCCEEDED",
            input_sha256="0" * 64,
            available_at=started_at,
            started_at=started_at,
            finished_at=started_at + timedelta(minutes=1),
        )

    def tearDown(self) -> None:
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())
        super().tearDown()

    def test_forward_and_reverse_preserve_the_reference(self) -> None:
        executor = MigrationExecutor(connection)
        executor.migrate([self.migrate_to])
        migrated_apps = executor.loader.project_state([self.migrate_to]).apps
        reference_model = migrated_apps.get_model(
            "studies", "StudyBibliographyReference"
        )
        reference = reference_model.objects.get(pk=self.reference_id)
        current_reference = reference_model.objects.get(pk=self.current_reference_id)
        self.assertFalse(reference.is_in_current_corpus)
        self.assertTrue(current_reference.is_in_current_corpus)

        executor = MigrationExecutor(connection)
        executor.migrate([self.migrate_from])
        restored_apps = executor.loader.project_state([self.migrate_from]).apps
        restored_reference_model = restored_apps.get_model(
            "studies", "StudyBibliographyReference"
        )
        self.assertTrue(
            restored_reference_model.objects.filter(pk=self.reference_id).exists()
        )
        self.assertTrue(
            restored_reference_model.objects.filter(
                pk=self.current_reference_id
            ).exists()
        )
