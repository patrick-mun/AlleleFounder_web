"""Tests du compilateur déterministe des entrées V2."""

from datetime import UTC, datetime

from allauth.account.models import EmailAddress
from allauth.mfa.models import Authenticator
from django.test import TestCase
from django.urls import reverse

from allelefounder.accounts.models import Membership, Organization, User
from allelefounder.evidence.models import (
    IndividualSource,
    SampleSourceAssignment,
    SourceFile,
    TargetGenotypeEvidence,
)
from allelefounder.snapshots.compiler import compile_study_inputs
from allelefounder.studies.models import (
    AnalyticalGroup,
    BiologicalSample,
    Family,
    GroupMembership,
    Individual,
    Study,
    TargetVariant,
)


class SnapshotCompilerTests(TestCase):
    def setUp(self) -> None:
        self.organization = Organization.objects.create(name="Laboratoire Alpha")
        self.user = User.objects.create_user(
            "compiler@example.test", "long-test-password-2026"
        )
        EmailAddress.objects.create(
            user=self.user, email=self.user.email, verified=True, primary=True
        )
        Authenticator.objects.create(
            user=self.user,
            type=Authenticator.Type.TOTP,
            data={"secret": "synthetic-encrypted-secret"},
        )
        Membership.objects.create(
            user=self.user,
            organization=self.organization,
            role=Membership.Role.ANALYST,
        )
        self.study = Study.objects.create(
            organization=self.organization,
            created_by=self.user,
            code="SYNTH-COMPILE",
            name="Compilation synthétique",
            assembly=Study.Assembly.GRCH38,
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
            validation_status=TargetVariant.ValidationStatus.CONFIRMED,
            validation_method=TargetVariant.ValidationMethod.SANGER,
            validated_at=datetime(2026, 1, 1, tzinfo=UTC),
            validation_reference="SYNTHETIC-REPORT-01",
        )
        family = Family.objects.create(study=self.study, family_code="FAM-01")
        self.individual = Individual.objects.create(
            study=self.study,
            family=family,
            individual_code="IND-01",
            sample_id="SAMPLE-01",
            group_label="GROUP-A",
        )

    def _attach_source_and_evidence(self) -> None:
        source = SourceFile.objects.create(
            organization=self.organization,
            study=self.study,
            original_name="synthetic.tsv",
            storage_key="managed/synthetic/source.blob",
            sha256="a" * 64,
            size_bytes=42,
            status=SourceFile.Status.VALIDATED,
            scan_status=SourceFile.ScanStatus.SIMULATED_CLEAN,
            qualification_status=(SourceFile.QualificationStatus.ACCEPTED_FOR_SNAPSHOT),
            qualification_version="acpa-structure-v1",
            array_type="CytoScan 750K Accel Array",
            genomic_build="hg38",
            row_count=1,
            materialized_sha256="b" * 64,
            materialized_size_bytes=84,
            registered_by=self.user,
            qualified_by=self.user,
            qualified_at=datetime(2026, 1, 1, tzinfo=UTC),
        )
        sample = BiologicalSample.objects.create(
            organization=self.organization,
            study=self.study,
            individual=self.individual,
            sample_id=self.individual.sample_id,
        )
        SampleSourceAssignment.objects.create(
            organization=self.organization,
            study=self.study,
            sample=sample,
            source_file=source,
            status=SampleSourceAssignment.Status.CONFIRMED,
            assignment_method=SampleSourceAssignment.AssignmentMethod.MANUAL,
            proposed_by=self.user,
            confirmed_by=self.user,
            confirmed_at=datetime(2026, 1, 1, tzinfo=UTC),
        )
        link = IndividualSource.objects.create(
            organization=self.organization,
            study=self.study,
            individual=self.individual,
            source_file=source,
            assignment_method=IndividualSource.AssignmentMethod.MANUAL,
            confirmed_by=self.user,
        )
        TargetGenotypeEvidence.objects.create(
            organization=self.organization,
            study=self.study,
            individual=self.individual,
            individual_source=link,
            genotype="A/G",
            genotype_source="synthetic-panel",
            measurement_method="manual-review",
            verification_status="CONFIRMED",
            recorded_by=self.user,
        )

    def _activate(self) -> None:
        self.client.force_login(self.user)
        session = self.client.session
        session["active_organization"] = str(self.organization.public_id)
        session.save()

    def test_compilation_is_byte_for_byte_deterministic(self) -> None:
        self._attach_source_and_evidence()

        first = compile_study_inputs(self.study)
        second = compile_study_inputs(self.study)

        self.assertTrue(first.is_ready)
        self.assertEqual(first.files, second.files)
        self.assertEqual(first.review_digest, second.review_digest)
        self.assertIn(b"SAMPLE-01", first.files["samples.tsv"])
        self.assertNotIn(b"A/G", first.files["samples.tsv"])
        self.assertIn(b"SAMPLE-01\tA/G", first.files["genotypes.tsv"])

    def test_missing_source_and_evidence_are_blocking(self) -> None:
        result = compile_study_inputs(self.study)

        self.assertFalse(result.is_ready)
        self.assertEqual(
            {item.code for item in result.diagnostics},
            {"SOURCE_MISSING", "GENOTYPE_MISSING"},
        )
        self.assertEqual(dict(result.files), {})

    def test_historical_link_alone_no_longer_feeds_a_new_snapshot(self) -> None:
        self._attach_source_and_evidence()
        SampleSourceAssignment.objects.all().delete()

        result = compile_study_inputs(self.study)

        self.assertFalse(result.is_ready)
        self.assertIn("SOURCE_MISSING", {item.code for item in result.diagnostics})
        self.assertTrue(IndividualSource.objects.filter(is_active=True).exists())

    def test_confirmed_source_must_be_accepted_for_snapshot(self) -> None:
        self._attach_source_and_evidence()
        SourceFile.objects.update(
            qualification_status=SourceFile.QualificationStatus.SECURITY_SCANNED,
            materialized_sha256="",
            materialized_size_bytes=0,
            qualification_version="",
            qualified_by=None,
            qualified_at=None,
        )

        result = compile_study_inputs(self.study)

        self.assertFalse(result.is_ready)
        self.assertIn(
            "SOURCE_NOT_ACCEPTED",
            {item.code for item in result.diagnostics},
        )

    def test_external_databases_are_not_required_for_compilation(self) -> None:
        self._attach_source_and_evidence()

        result = compile_study_inputs(self.study)

        self.assertTrue(result.is_ready)
        variant = result.files["variant.yaml"]
        self.assertIn(b'source_id: "SANGER:SYNTHETIC-REPORT-01"', variant)
        self.assertNotIn(b"synthetic-reference", variant)
        self.assertNotIn(b"synthetic-annotation", variant)

    def test_pipeline_lists_only_approved_control_group_labels(self) -> None:
        self._attach_source_and_evidence()
        self.individual.group_label = "CONTROL"
        self.individual.save(update_fields=("group_label",))
        sample = BiologicalSample.objects.get(individual=self.individual)
        group = AnalyticalGroup.objects.create(
            organization=self.organization,
            study=self.study,
            group_code="CONTROL",
            label="Témoins synthétiques",
            role=AnalyticalGroup.Role.INDEPENDENT_CONTROL,
            status=AnalyticalGroup.Status.APPROVED,
            created_by=self.user,
            approved_by=self.user,
        )
        GroupMembership.objects.create(
            organization=self.organization,
            study=self.study,
            group=group,
            sample=sample,
            added_by=self.user,
        )

        result = compile_study_inputs(self.study)

        self.assertIn(
            b'control_group_labels:\n        - "CONTROL"',
            result.files["pipeline.yaml"],
        )

    def test_pending_internal_validation_is_blocking(self) -> None:
        self._attach_source_and_evidence()
        target = self.study.target_variant
        target.validation_status = TargetVariant.ValidationStatus.PENDING
        target.validation_method = ""
        target.validated_at = None
        target.reference_source = "external-reference"
        target.reference_confirmed_at = datetime(2026, 1, 1, tzinfo=UTC)
        target.annotation_source = "external-annotation"
        target.annotation_confirmed_at = datetime(2026, 1, 2, tzinfo=UTC)
        target.save()

        result = compile_study_inputs(self.study)

        self.assertFalse(result.is_ready)
        self.assertIn(
            "TARGET_VALIDATION_PENDING",
            {item.code for item in result.diagnostics},
        )

    def test_review_and_download_are_tenant_scoped(self) -> None:
        self._attach_source_and_evidence()
        hidden_organization = Organization.objects.create(name="Laboratoire Beta")
        hidden_study = Study.objects.create(
            organization=hidden_organization,
            created_by=self.user,
            code="HIDDEN-COMPILE",
            name="Compilation cachée",
            assembly=Study.Assembly.GRCH38,
        )
        self._activate()

        review = self.client.get(
            reverse("snapshots:review", args=(self.study.public_id,))
        )
        download = self.client.get(
            reverse(
                "snapshots:download-preview",
                args=(self.study.public_id, "samples.tsv"),
            )
        )
        hidden = self.client.get(
            reverse("snapshots:review", args=(hidden_study.public_id,))
        )

        self.assertContains(review, "Préparation complète")
        self.assertContains(review, "Préparation étape 7")
        self.assertContains(
            review,
            'aria-label="Actions de préparation de l’étude"',
        )
        self.assertContains(review, 'data-current="true"', count=1)
        self.assertContains(
            review,
            reverse("snapshots:freeze", args=(self.study.public_id,)),
        )
        self.assertEqual(download.status_code, 200)
        self.assertEqual(download["X-Content-Type-Options"], "nosniff")
        self.assertIn(b"SAMPLE-01", download.content)
        self.assertEqual(hidden.status_code, 404)
