"""Tests des dépôts gérés, rattachements et preuves explicites."""

import tempfile
from pathlib import Path

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings

from allelefounder.accounts.models import Organization, User
from allelefounder.evidence.models import (
    IndividualSource,
    SampleSourceAssignment,
    SourceFile,
    TargetGenotypeEvidence,
)
from allelefounder.evidence.services import (
    confirm_sample_source_assignment,
    deactivate_sample_source_assignment,
    save_genotype_evidence,
    save_individual_with_upload,
    upload_source_files,
)
from allelefounder.studies.models import (
    BiologicalSample,
    Family,
    Individual,
    SampleExternalIdentifier,
    Study,
    TargetVariant,
)
from allelefounder.studies.services import StudyRevisionConflict


class EvidenceServiceTests(TestCase):
    def setUp(self) -> None:
        self.organization = Organization.objects.create(name="Laboratoire Alpha")
        self.user = User.objects.create_user(
            "analyst@example.test", "long-test-password-2026"
        )
        self.study = Study.objects.create(
            organization=self.organization,
            created_by=self.user,
            code="SYNTH-01",
            name="Étude synthétique",
            assembly=Study.Assembly.GRCH38,
        )
        self.family = Family.objects.create(study=self.study, family_code="FAM-01")
        TargetVariant.objects.create(
            study=self.study,
            assembly=self.study.assembly,
            gene="GENE1",
            chromosome=1,
            position_bp=123,
            ref="A",
            alt="G",
            transcript="NM_000001.1",
            hgvs_c="c.1A>G",
            project_variant_id="VAR-01",
        )

    def _upload(
        self,
        name: str = "source.tsv",
        content: bytes = b"sample\tmarker\nSYNTH-01\trs1\n",
    ) -> SimpleUploadedFile:
        return SimpleUploadedFile(
            name,
            content,
            content_type="text/tab-separated-values",
        )

    def _create_individual(
        self, root: str, *, code: str = "IND-01", confirm: bool = True
    ) -> Individual:
        with override_settings(
            EVIDENCE_STORAGE_ROOT=root,
            EVIDENCE_SCANNER_MODE="simulated-clean",
        ):
            individual = save_individual_with_upload(
                organization=self.organization,
                study=self.study,
                family=self.family,
                individual=None,
                actor=self.user,
                expected_revision=self.study.revision,
                values={
                    "individual_code": code,
                    "sample_id": f"SAMPLE-{code}",
                    "group_label": "GROUP-A",
                },
                source_upload=self._upload(f"{code}.tsv"),
            )
        self.study.refresh_from_db()
        if confirm:
            self._confirm_assignment(individual)
        return individual

    def _confirm_assignment(self, individual: Individual) -> SampleSourceAssignment:
        self.study.refresh_from_db()
        sample = BiologicalSample.objects.get(individual=individual, is_primary=True)
        assignment = SampleSourceAssignment.objects.get(
            source_file__study=self.study,
            source_file__original_name=f"{individual.individual_code}.tsv",
            is_active=True,
        )
        confirmed = confirm_sample_source_assignment(
            organization=self.organization,
            study=self.study,
            assignment=assignment,
            sample=sample,
            actor=self.user,
            expected_revision=self.study.revision,
        )
        self.study.refresh_from_db()
        return confirmed

    def test_creation_records_managed_source_and_fingerprint_together(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            individual = self._create_individual(root, confirm=False)

        assignment = SampleSourceAssignment.objects.get(is_active=True)
        self.assertEqual(
            assignment.status,
            SampleSourceAssignment.Status.PENDING_CONFIRMATION,
        )
        self.assertFalse(IndividualSource.objects.exists())
        assignment = self._confirm_assignment(individual)

        link = IndividualSource.objects.select_related("source_file").get(
            individual=individual, is_active=True
        )
        self.assertEqual(
            link.assignment_method, IndividualSource.AssignmentMethod.MANUAL
        )
        self.assertEqual(link.source_file.status, SourceFile.Status.VALIDATED)
        self.assertEqual(
            link.source_file.storage_backend, SourceFile.StorageBackend.MANAGED_UPLOAD
        )
        self.assertEqual(link.source_file.registered_by, self.user)
        self.assertEqual(len(link.source_file.sha256), 64)
        self.assertNotIn("IND-01.tsv", link.source_file.storage_key)
        self.assertEqual(assignment.confirmed_by, self.user)
        self.assertFalse(assignment.is_usable)
        self.assertEqual(
            assignment.obsolescence_reason,
            "Qualification ACPA incomplète",
        )
        SourceFile.objects.filter(pk=link.source_file_id).update(
            status=SourceFile.Status.UNAVAILABLE
        )
        assignment = SampleSourceAssignment.objects.select_related(
            "sample", "source_file", "matched_external_identifier"
        ).get(pk=assignment.pk)
        self.assertFalse(assignment.is_usable)
        self.assertEqual(
            assignment.obsolescence_reason,
            "Source devenue indisponible",
        )

    def test_creation_without_source_keeps_sample_and_external_reference(self) -> None:
        individual = save_individual_with_upload(
            organization=self.organization,
            study=self.study,
            family=self.family,
            individual=None,
            actor=self.user,
            expected_revision=self.study.revision,
            values={
                "individual_code": "IND-NO-FILE",
                "sample_id": "SAMPLE-NO-FILE",
                "group_label": "GROUP-A",
            },
            source_upload=None,
            external_identifier_values={
                "identifier_type": SampleExternalIdentifier.IdentifierType.LAB_SAMPLE,
                "issuer": "Laboratoire synthétique",
                "value": "LAB-0042",
            },
        )

        sample = BiologicalSample.objects.get(individual=individual)
        identifier = sample.external_identifiers.get(is_active=True)
        self.assertEqual(identifier.value, "LAB-0042")
        self.assertEqual(identifier.recorded_by, self.user)
        self.assertFalse(individual.source_links.exists())
        self.assertTrue(
            self.study.revision_events.filter(action="study.individual_added").exists()
        )

    def test_batch_upload_only_proposes_an_exact_external_reference(self) -> None:
        matched = save_individual_with_upload(
            organization=self.organization,
            study=self.study,
            family=self.family,
            individual=None,
            actor=self.user,
            expected_revision=self.study.revision,
            values={
                "individual_code": "IND-MATCHED",
                "sample_id": "SAMPLE-MATCHED",
                "group_label": "GROUP-A",
            },
            source_upload=None,
            external_identifier_values={
                "identifier_type": SampleExternalIdentifier.IdentifierType.LAB_SAMPLE,
                "issuer": "Laboratoire synthétique",
                "value": "LAB-0042",
            },
        )
        self.study.refresh_from_db()
        unmatched = save_individual_with_upload(
            organization=self.organization,
            study=self.study,
            family=self.family,
            individual=None,
            actor=self.user,
            expected_revision=self.study.revision,
            values={
                "individual_code": "IND-UNMATCHED",
                "sample_id": "SAMPLE-UNMATCHED",
                "group_label": "GROUP-A",
            },
            source_upload=None,
        )
        self.study.refresh_from_db()

        with (
            tempfile.TemporaryDirectory() as root,
            override_settings(
                EVIDENCE_STORAGE_ROOT=root,
                EVIDENCE_SCANNER_MODE="simulated-clean",
            ),
        ):
            assignments = upload_source_files(
                organization=self.organization,
                study=self.study,
                actor=self.user,
                expected_revision=self.study.revision,
                uploads=[
                    self._upload("LAB-0042.tsv", b"sample\tmarker\nA\trs1\n"),
                    self._upload(
                        "SAMPLE-UNMATCHED.tsv",
                        b"sample\tmarker\nB\trs2\n",
                    ),
                ],
            )

        proposed = next(
            item
            for item in assignments
            if item.source_file.original_name == "LAB-0042.tsv"
        )
        not_inferred = next(
            item
            for item in assignments
            if item.source_file.original_name == "SAMPLE-UNMATCHED.tsv"
        )
        self.assertEqual(proposed.sample.individual, matched)
        self.assertEqual(
            proposed.status,
            SampleSourceAssignment.Status.PENDING_CONFIRMATION,
        )
        self.assertEqual(
            proposed.assignment_method,
            SampleSourceAssignment.AssignmentMethod.EXTERNAL_IDENTIFIER,
        )
        self.assertIsNone(not_inferred.sample)
        self.assertEqual(
            not_inferred.status,
            SampleSourceAssignment.Status.UNASSIGNED,
        )
        self.assertFalse(unmatched.source_links.exists())
        self.assertFalse(matched.source_links.exists())

        self.study.refresh_from_db()
        confirm_sample_source_assignment(
            organization=self.organization,
            study=self.study,
            assignment=proposed,
            sample=proposed.sample,
            actor=self.user,
            expected_revision=self.study.revision,
        )

        link = matched.source_links.get(is_active=True)
        self.assertEqual(
            link.assignment_method,
            IndividualSource.AssignmentMethod.SUGGESTION_CONFIRMED,
        )

    def test_deactivation_keeps_assignment_history(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            individual = self._create_individual(root)
        assignment = SampleSourceAssignment.objects.get(
            sample__individual=individual,
            is_active=True,
        )

        deactivate_sample_source_assignment(
            organization=self.organization,
            study=self.study,
            assignment=assignment,
            actor=self.user,
            expected_revision=self.study.revision,
        )

        assignment.refresh_from_db()
        self.assertFalse(assignment.is_active)
        self.assertEqual(
            assignment.deactivation_reason,
            SampleSourceAssignment.DeactivationReason.WITHDRAWN,
        )
        self.assertEqual(assignment.deactivated_by, self.user)
        self.assertFalse(individual.source_links.filter(is_active=True).exists())

    def test_external_reference_cannot_identify_two_samples(self) -> None:
        reference = {
            "identifier_type": SampleExternalIdentifier.IdentifierType.LAB_SAMPLE,
            "issuer": "Laboratoire synthétique",
            "value": "LAB-SHARED",
        }
        save_individual_with_upload(
            organization=self.organization,
            study=self.study,
            family=self.family,
            individual=None,
            actor=self.user,
            expected_revision=self.study.revision,
            values={
                "individual_code": "IND-01",
                "sample_id": "SAMPLE-01",
                "group_label": "GROUP-A",
            },
            source_upload=None,
            external_identifier_values=reference,
        )
        self.study.refresh_from_db()

        with self.assertRaisesMessage(ValidationError, "déjà attribuée"):
            save_individual_with_upload(
                organization=self.organization,
                study=self.study,
                family=self.family,
                individual=None,
                actor=self.user,
                expected_revision=self.study.revision,
                values={
                    "individual_code": "IND-02",
                    "sample_id": "SAMPLE-02",
                    "group_label": "GROUP-A",
                },
                source_upload=None,
                external_identifier_values=reference,
            )

        self.assertFalse(Individual.objects.filter(sample_id="SAMPLE-02").exists())
        self.assertFalse(
            BiologicalSample.objects.filter(sample_id="SAMPLE-02").exists()
        )

    def test_same_content_is_recorded_as_a_conflict(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            self._create_individual(root)
            with override_settings(
                EVIDENCE_STORAGE_ROOT=root,
                EVIDENCE_SCANNER_MODE="simulated-clean",
            ):
                save_individual_with_upload(
                    organization=self.organization,
                    study=self.study,
                    family=self.family,
                    individual=None,
                    actor=self.user,
                    expected_revision=self.study.revision,
                    values={
                        "individual_code": "IND-02",
                        "sample_id": "SAMPLE-02",
                        "group_label": "GROUP-A",
                    },
                    source_upload=self._upload("second-name.tsv"),
                )

        second = Individual.objects.get(individual_code="IND-02")
        conflict = SampleSourceAssignment.objects.get(
            sample__individual=second,
            is_active=True,
        )
        self.assertEqual(conflict.status, SampleSourceAssignment.Status.CONFLICT)
        self.assertEqual(
            conflict.conflict_code,
            SampleSourceAssignment.ConflictCode.DUPLICATE_CONTENT,
        )
        self.assertFalse(second.source_links.filter(is_active=True).exists())

    def test_edit_without_new_file_keeps_current_source(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            individual = self._create_individual(root)
            source_id = individual.source_links.get(is_active=True).source_file_id
            save_individual_with_upload(
                organization=self.organization,
                study=self.study,
                family=self.family,
                individual=individual,
                actor=self.user,
                expected_revision=self.study.revision,
                values={
                    "individual_code": individual.individual_code,
                    "sample_id": individual.sample_id,
                    "group_label": "GROUP-B",
                },
                source_upload=None,
            )

        self.assertEqual(
            individual.source_links.get(is_active=True).source_file_id, source_id
        )

    def test_storage_unavailable_rolls_back_individual_and_source(self) -> None:
        with (
            override_settings(
                EVIDENCE_STORAGE_ROOT=None,
                EVIDENCE_SCANNER_MODE="simulated-clean",
            ),
            self.assertRaisesMessage(ValidationError, "n’est pas configuré"),
        ):
            save_individual_with_upload(
                organization=self.organization,
                study=self.study,
                family=self.family,
                individual=None,
                actor=self.user,
                expected_revision=self.study.revision,
                values={
                    "individual_code": "IND-STORAGE",
                    "sample_id": "SAMPLE-STORAGE",
                    "group_label": "GROUP-A",
                },
                source_upload=self._upload(),
            )

        self.study.refresh_from_db()
        self.assertEqual(self.study.revision, 1)
        self.assertFalse(Individual.objects.filter(sample_id="SAMPLE-STORAGE").exists())
        self.assertFalse(BiologicalSample.objects.exists())
        self.assertFalse(SourceFile.objects.exists())

    def test_unavailable_scanner_rolls_back_and_removes_rejected_blob(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            with (
                override_settings(
                    EVIDENCE_STORAGE_ROOT=root,
                    EVIDENCE_SCANNER_MODE="unavailable",
                ),
                self.assertRaisesMessage(ValidationError, "contrôle technique"),
            ):
                save_individual_with_upload(
                    organization=self.organization,
                    study=self.study,
                    family=self.family,
                    individual=None,
                    actor=self.user,
                    expected_revision=self.study.revision,
                    values={
                        "individual_code": "IND-SCAN",
                        "sample_id": "SAMPLE-SCAN",
                        "group_label": "GROUP-A",
                    },
                    source_upload=self._upload(),
                )

            stored_files = [path for path in Path(root).rglob("*") if path.is_file()]

        self.study.refresh_from_db()
        self.assertEqual(self.study.revision, 1)
        self.assertEqual(stored_files, [])
        self.assertFalse(Individual.objects.filter(sample_id="SAMPLE-SCAN").exists())
        self.assertFalse(SourceFile.objects.exists())

    def test_replacing_source_deactivates_old_link_and_target_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            individual = self._create_individual(root)
            old_link = individual.source_links.get(is_active=True)
            old_assignment = SampleSourceAssignment.objects.get(
                sample__individual=individual,
                is_active=True,
            )
            evidence = save_genotype_evidence(
                organization=self.organization,
                study=self.study,
                individual=individual,
                actor=self.user,
                expected_revision=self.study.revision,
                values={
                    "genotype": "A/G",
                    "genotype_source": "synthetic-panel",
                    "measurement_method": "manual-review",
                    "verification_status": "CONFIRMED",
                },
            )
            self.study.refresh_from_db()

            with override_settings(
                EVIDENCE_STORAGE_ROOT=root,
                EVIDENCE_SCANNER_MODE="simulated-clean",
            ):
                save_individual_with_upload(
                    organization=self.organization,
                    study=self.study,
                    family=self.family,
                    individual=individual,
                    actor=self.user,
                    expected_revision=self.study.revision,
                    values={
                        "individual_code": individual.individual_code,
                        "sample_id": individual.sample_id,
                        "group_label": individual.group_label,
                    },
                    source_upload=self._upload(
                        "replacement.tsv",
                        b"sample\tmarker\nSYNTH-01\trs2\n",
                    ),
                )
            pending = SampleSourceAssignment.objects.get(
                source_file__original_name="replacement.tsv",
                is_active=True,
            )
            sample = BiologicalSample.objects.get(
                individual=individual, is_primary=True
            )
            self.study.refresh_from_db()
            replacement = confirm_sample_source_assignment(
                organization=self.organization,
                study=self.study,
                assignment=pending,
                sample=sample,
                actor=self.user,
                expected_revision=self.study.revision,
            )

        old_link.refresh_from_db()
        old_assignment.refresh_from_db()
        evidence.refresh_from_db()
        active_link = individual.source_links.get(is_active=True)
        self.assertNotEqual(active_link.pk, old_link.pk)
        self.assertFalse(old_link.is_active)
        self.assertIsNotNone(old_link.deactivated_at)
        self.assertFalse(old_assignment.is_active)
        self.assertEqual(replacement.supersedes, old_assignment)
        self.assertEqual(
            old_assignment.deactivation_reason,
            SampleSourceAssignment.DeactivationReason.REPLACED,
        )
        self.assertFalse(evidence.is_active)
        self.assertIsNotNone(evidence.deactivated_at)
        self.assertFalse(
            TargetGenotypeEvidence.objects.filter(
                individual=individual, is_active=True
            ).exists()
        )

    def test_stale_second_user_update_is_rejected_without_side_effect(self) -> None:
        second_user = User.objects.create_user(
            "second-analyst@example.test", "long-test-password-2026"
        )
        with tempfile.TemporaryDirectory() as root:
            individual = self._create_individual(root)
            shared_revision = self.study.revision
            save_individual_with_upload(
                organization=self.organization,
                study=self.study,
                family=self.family,
                individual=individual,
                actor=self.user,
                expected_revision=shared_revision,
                values={
                    "individual_code": individual.individual_code,
                    "sample_id": individual.sample_id,
                    "group_label": "FIRST-UPDATE",
                },
                source_upload=None,
            )

            with self.assertRaises(StudyRevisionConflict):
                save_individual_with_upload(
                    organization=self.organization,
                    study=self.study,
                    family=self.family,
                    individual=individual,
                    actor=second_user,
                    expected_revision=shared_revision,
                    values={
                        "individual_code": individual.individual_code,
                        "sample_id": individual.sample_id,
                        "group_label": "STALE-UPDATE",
                    },
                    source_upload=self._upload(
                        "stale.tsv",
                        b"sample\tmarker\nSYNTH-01\trs3\n",
                    ),
                )

        individual.refresh_from_db()
        self.assertEqual(individual.group_label, "FIRST-UPDATE")
        self.assertEqual(individual.source_links.filter(is_active=True).count(), 1)
        self.assertEqual(SourceFile.objects.count(), 1)

    def test_services_reject_study_from_another_organization(self) -> None:
        other_organization = Organization.objects.create(name="Laboratoire Beta")
        other_study = Study.objects.create(
            organization=other_organization,
            created_by=self.user,
            code="HIDDEN-01",
            name="Étude isolée",
            assembly=Study.Assembly.GRCH38,
        )
        other_family = Family.objects.create(
            study=other_study, family_code="HIDDEN-FAM"
        )

        with (
            tempfile.TemporaryDirectory() as root,
            override_settings(
                EVIDENCE_STORAGE_ROOT=root,
                EVIDENCE_SCANNER_MODE="simulated-clean",
            ),
            self.assertRaisesMessage(ValidationError, "n’est pas accessible"),
        ):
            save_individual_with_upload(
                organization=self.organization,
                study=other_study,
                family=other_family,
                individual=None,
                actor=self.user,
                expected_revision=other_study.revision,
                values={
                    "individual_code": "HIDDEN-IND",
                    "sample_id": "HIDDEN-SAMPLE",
                    "group_label": "HIDDEN-GROUP",
                },
                source_upload=self._upload("hidden.tsv"),
            )

        self.assertFalse(other_study.individuals.exists())
        self.assertFalse(other_study.source_files.exists())

    def test_explicit_target_evidence_uses_the_active_source(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            individual = self._create_individual(root)

        evidence = save_genotype_evidence(
            organization=self.organization,
            study=self.study,
            individual=individual,
            actor=self.user,
            expected_revision=self.study.revision,
            values={
                "genotype": "A/G",
                "genotype_source": "synthetic-panel",
                "measurement_method": "manual-review",
                "verification_status": "CONFIRMED",
            },
        )

        self.assertTrue(evidence.individual_source.is_active)
        self.assertEqual(evidence.genotype, "A/G")

    def test_rejects_clinical_provenance_and_unknown_allele(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            individual = self._create_individual(root)

        for genotype, provenance in (
            ("A/G", "clinical_status"),
            ("T/T", "synthetic-panel"),
        ):
            with (
                self.subTest(genotype=genotype, provenance=provenance),
                self.assertRaises(ValidationError),
            ):
                save_genotype_evidence(
                    organization=self.organization,
                    study=self.study,
                    individual=individual,
                    actor=self.user,
                    expected_revision=self.study.revision,
                    values={
                        "genotype": genotype,
                        "genotype_source": provenance,
                        "measurement_method": "manual-review",
                        "verification_status": "DECLARED",
                    },
                )
