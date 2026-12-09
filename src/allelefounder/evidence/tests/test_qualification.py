"""Tests de qualification structurelle des exports ACPA synthétiques."""

import tempfile
from pathlib import Path

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings

from allelefounder.accounts.models import Organization, User
from allelefounder.evidence.models import (
    SampleSourceAssignment,
    SourceFile,
    SourceQualificationEvent,
)
from allelefounder.evidence.qualification import (
    SourceQualificationFailure,
    qualify_acpa_content,
)
from allelefounder.evidence.services import (
    confirm_sample_source_assignment,
    qualify_confirmed_source,
    upload_source_files,
)
from allelefounder.studies.models import BiologicalSample, Family, Individual, Study

SYNTHETIC_ACPA = (
    b"# Array Type Name: CytoScan 750K Accel Array\r\n"
    b"# UCSC Genomic Version: hg38\r\n"
    b"Probe Set ID\tForward Strand Base Calls\tdbSNP RS ID\tChromosome\t"
    b"Chromosomal Position\r\n"
    b"probe-001\tAA\trs000001\t1\t123\r\n"
)


class AcpaQualificationParserTests(TestCase):
    def test_materialization_is_deterministic_and_normalizes_line_endings(self) -> None:
        first = qualify_acpa_content(SYNTHETIC_ACPA, expected_assembly="GRCh38")
        second = qualify_acpa_content(SYNTHETIC_ACPA, expected_assembly="GRCh38")

        self.assertEqual(first, second)
        self.assertEqual(
            first.materialized_content,
            SYNTHETIC_ACPA.replace(b"\r\n", b"\n"),
        )
        self.assertNotIn(b"\r", first.materialized_content)
        self.assertTrue(first.materialized_content.endswith(b"\n"))
        self.assertEqual(first.row_count, 1)
        self.assertEqual(first.genomic_build, "hg38")

    def test_extension_like_text_without_acpa_structure_is_rejected(self) -> None:
        with self.assertRaises(SourceQualificationFailure) as context:
            qualify_acpa_content(
                b"sample\tmarker\nSYNTH-01\trs1\n",
                expected_assembly="GRCh38",
            )

        self.assertEqual(context.exception.code, "ACPA_METADATA_MISSING")
        self.assertNotIn("SYNTH-01", context.exception.message)

    def test_wrong_assembly_is_rejected_without_exposing_content(self) -> None:
        with self.assertRaises(SourceQualificationFailure) as context:
            qualify_acpa_content(SYNTHETIC_ACPA, expected_assembly="GRCh37")

        self.assertEqual(context.exception.code, "ACPA_ASSEMBLY_MISMATCH")
        self.assertNotIn("probe-001", context.exception.message)


class SourceQualificationServiceTests(TestCase):
    def setUp(self) -> None:
        self.organization = Organization.objects.create(name="Laboratoire Alpha")
        self.user = User.objects.create_user(
            "qualification@example.test", "long-test-password-2026"
        )
        self.study = Study.objects.create(
            organization=self.organization,
            created_by=self.user,
            code="SYNTH-QUALIFY",
            name="Qualification synthétique",
            assembly=Study.Assembly.GRCH38,
        )
        family = Family.objects.create(study=self.study, family_code="FAM-01")
        self.individual = Individual.objects.create(
            study=self.study,
            family=family,
            individual_code="IND-01",
            sample_id="SAMPLE-01",
            group_label="GROUP-A",
        )
        self.sample = BiologicalSample.objects.create(
            organization=self.organization,
            study=self.study,
            individual=self.individual,
            sample_id=self.individual.sample_id,
        )

    def _confirmed_assignment(
        self, root: str, *, content: bytes = SYNTHETIC_ACPA
    ) -> SampleSourceAssignment:
        with override_settings(
            EVIDENCE_STORAGE_ROOT=root,
            EVIDENCE_SCANNER_MODE="simulated-clean",
        ):
            assignments = upload_source_files(
                organization=self.organization,
                study=self.study,
                actor=self.user,
                expected_revision=self.study.revision,
                uploads=[
                    SimpleUploadedFile(
                        "synthetic-acpa.txt",
                        content,
                        content_type="text/plain",
                    )
                ],
            )
        self.study.refresh_from_db()
        assignment = assignments[0]
        assignment = confirm_sample_source_assignment(
            organization=self.organization,
            study=self.study,
            assignment=assignment,
            sample=self.sample,
            actor=self.user,
            expected_revision=self.study.revision,
        )
        self.study.refresh_from_db()
        return assignment

    def test_confirmed_source_reaches_accepted_state_with_append_only_history(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as root:
            assignment = self._confirmed_assignment(root)
            with override_settings(EVIDENCE_STORAGE_ROOT=root):
                result = qualify_confirmed_source(
                    organization=self.organization,
                    study=self.study,
                    assignment=assignment,
                    actor=self.user,
                    expected_revision=self.study.revision,
                )

        source = SourceFile.objects.get(pk=assignment.source_file_id)
        self.assertTrue(result.accepted)
        self.assertTrue(source.is_accepted_for_snapshot)
        self.assertEqual(source.row_count, 1)
        self.assertEqual(source.qualified_by, self.user)
        self.assertEqual(
            source.qualification_events.filter(
                outcome=SourceQualificationEvent.Outcome.FAILED
            ).count(),
            0,
        )
        self.assertEqual(
            source.qualification_events.last().stage,
            SourceFile.QualificationStatus.ACCEPTED_FOR_SNAPSHOT,
        )
        assignment.refresh_from_db()
        self.assertTrue(assignment.is_usable)

    def test_invalid_content_is_rejected_with_safe_diagnostic(self) -> None:
        invalid = b"sample\tmarker\nSYNTHETIC-PARTICIPANT\trs1\n"
        with tempfile.TemporaryDirectory() as root:
            assignment = self._confirmed_assignment(root, content=invalid)
            with override_settings(EVIDENCE_STORAGE_ROOT=root):
                result = qualify_confirmed_source(
                    organization=self.organization,
                    study=self.study,
                    assignment=assignment,
                    actor=self.user,
                    expected_revision=self.study.revision,
                )

        source = SourceFile.objects.get(pk=assignment.source_file_id)
        self.assertFalse(result.accepted)
        self.assertEqual(source.status, SourceFile.Status.REJECTED)
        self.assertNotIn("SYNTHETIC-PARTICIPANT", result.message)
        failed = source.qualification_events.get(
            outcome=SourceQualificationEvent.Outcome.FAILED
        )
        self.assertEqual(failed.diagnostic_code, "ACPA_METADATA_MISSING")
        self.assertNotIn("SYNTHETIC-PARTICIPANT", failed.safe_message)

    def test_storage_tampering_is_detected_before_content_parsing(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            assignment = self._confirmed_assignment(root)
            source = assignment.source_file
            Path(root, source.storage_key).write_bytes(b"tampered")
            with override_settings(EVIDENCE_STORAGE_ROOT=root):
                result = qualify_confirmed_source(
                    organization=self.organization,
                    study=self.study,
                    assignment=assignment,
                    actor=self.user,
                    expected_revision=self.study.revision,
                )

        self.assertFalse(result.accepted)
        self.assertEqual(result.code, "STORAGE_INTEGRITY_MISMATCH")
