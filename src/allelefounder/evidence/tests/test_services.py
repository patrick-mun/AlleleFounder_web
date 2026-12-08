"""Tests des invariants métier de rattachement et de preuve."""

import tempfile

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings

from allelefounder.accounts.models import Organization, User
from allelefounder.evidence.models import IndividualSource, SourceFile
from allelefounder.evidence.services import (
    assign_source,
    save_genotype_evidence,
    upload_source_files,
)
from allelefounder.studies.models import Family, Individual, Study, TargetVariant


class EvidenceServiceTests(TestCase):
    def setUp(self) -> None:
        self.organization = Organization.objects.create(name="Laboratoire Alpha")
        self.other_organization = Organization.objects.create(name="Laboratoire Beta")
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
        self.individual = Individual.objects.create(
            study=self.study,
            family=self.family,
            individual_code="IND-01",
            sample_id="SAMPLE-01",
            clinical_status=Individual.ClinicalStatus.AFFECTED,
        )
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

    def _upload(self, root: str) -> SourceFile:
        with override_settings(
            EVIDENCE_STORAGE_ROOT=root,
            EVIDENCE_MAX_UPLOAD_BYTES=1024,
            EVIDENCE_ALLOWED_EXTENSIONS=frozenset({".tsv"}),
            EVIDENCE_SCANNER_MODE="simulated-clean",
        ):
            outcomes = upload_source_files(
                organization=self.organization,
                study=self.study,
                actor=self.user,
                expected_revision=self.study.revision,
                uploads=[
                    SimpleUploadedFile(
                        "SAMPLE-01.tsv",
                        b"SAMPLE_ID\tGENOTYPE\nSAMPLE-01\tA/G\n",
                    )
                ],
            )
        self.assertTrue(outcomes[0].accepted)
        self.study.refresh_from_db()
        return SourceFile.objects.get(study=self.study)

    def test_upload_suggests_but_does_not_assign_individual(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            source = self._upload(root)

        self.assertEqual(source.suggested_individual, self.individual)
        self.assertFalse(IndividualSource.objects.exists())
        self.assertEqual(source.scan_status, SourceFile.ScanStatus.SIMULATED_CLEAN)

    def test_manual_assignment_then_versioned_target_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            source = self._upload(root)
            link = assign_source(
                organization=self.organization,
                study=self.study,
                source=source,
                individual=self.individual,
                actor=self.user,
                expected_revision=self.study.revision,
            )
        self.study.refresh_from_db()

        first = save_genotype_evidence(
            organization=self.organization,
            study=self.study,
            individual=self.individual,
            actor=self.user,
            expected_revision=self.study.revision,
            values={
                "genotype": "A/G",
                "genotype_source": "synthetic-panel",
                "measurement_method": "manual-review",
                "verification_status": "DECLARED",
            },
        )
        self.study.refresh_from_db()
        second = save_genotype_evidence(
            organization=self.organization,
            study=self.study,
            individual=self.individual,
            actor=self.user,
            expected_revision=self.study.revision,
            values={
                "genotype": "G/G",
                "genotype_source": "synthetic-panel",
                "measurement_method": "manual-review",
                "verification_status": "CONFIRMED",
            },
        )

        first.refresh_from_db()
        self.assertEqual(link.assignment_method, "SUGGESTION_CONFIRMED")
        self.assertFalse(first.is_active)
        self.assertEqual(second.version, 2)

    def test_rejects_genotype_outside_explicit_target_alleles(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            source = self._upload(root)
            assign_source(
                organization=self.organization,
                study=self.study,
                source=source,
                individual=self.individual,
                actor=self.user,
                expected_revision=self.study.revision,
            )
        self.study.refresh_from_db()

        with self.assertRaises(ValidationError):
            save_genotype_evidence(
                organization=self.organization,
                study=self.study,
                individual=self.individual,
                actor=self.user,
                expected_revision=self.study.revision,
                values={
                    "genotype": "T/T",
                    "genotype_source": "synthetic-panel",
                    "measurement_method": "manual-review",
                    "verification_status": "DECLARED",
                },
            )

    def test_rejects_clinical_or_group_provenance(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            source = self._upload(root)
            assign_source(
                organization=self.organization,
                study=self.study,
                source=source,
                individual=self.individual,
                actor=self.user,
                expected_revision=self.study.revision,
            )
        self.study.refresh_from_db()

        with self.assertRaises(ValidationError):
            save_genotype_evidence(
                organization=self.organization,
                study=self.study,
                individual=self.individual,
                actor=self.user,
                expected_revision=self.study.revision,
                values={
                    "genotype": "A/G",
                    "genotype_source": "clinical_status",
                    "measurement_method": "manual-review",
                    "verification_status": "DECLARED",
                },
            )

    def test_source_cannot_be_assigned_to_two_individuals(self) -> None:
        second = Individual.objects.create(
            study=self.study,
            family=self.family,
            individual_code="IND-02",
            sample_id="SAMPLE-02",
        )
        with tempfile.TemporaryDirectory() as root:
            source = self._upload(root)
            assign_source(
                organization=self.organization,
                study=self.study,
                source=source,
                individual=self.individual,
                actor=self.user,
                expected_revision=self.study.revision,
            )
            self.study.refresh_from_db()
            with self.assertRaises(ValidationError):
                assign_source(
                    organization=self.organization,
                    study=self.study,
                    source=source,
                    individual=second,
                    actor=self.user,
                    expected_revision=self.study.revision,
                )

    def test_unavailable_scanner_rejects_without_false_validation(self) -> None:
        with (
            tempfile.TemporaryDirectory() as root,
            override_settings(
                EVIDENCE_STORAGE_ROOT=root,
                EVIDENCE_MAX_UPLOAD_BYTES=1024,
                EVIDENCE_ALLOWED_EXTENSIONS=frozenset({".tsv"}),
                EVIDENCE_SCANNER_MODE="unavailable",
            ),
        ):
            outcomes = upload_source_files(
                organization=self.organization,
                study=self.study,
                actor=self.user,
                expected_revision=self.study.revision,
                uploads=[
                    SimpleUploadedFile(
                        "SAMPLE-01.tsv", b"SAMPLE_ID\tVALUE\nSAMPLE-01\tA/G\n"
                    )
                ],
            )

        source = SourceFile.objects.get(study=self.study)
        self.assertFalse(outcomes[0].accepted)
        self.assertEqual(source.status, SourceFile.Status.REJECTED)
        self.assertEqual(source.scan_status, SourceFile.ScanStatus.FAILED)
