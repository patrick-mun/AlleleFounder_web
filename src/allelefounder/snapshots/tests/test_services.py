"""Tests du gel, de l'intégrité et de l'isolation des instantanés."""

from __future__ import annotations

import hashlib
import json
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from allauth.account.models import EmailAddress
from allauth.mfa.models import Authenticator
from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from django.urls import reverse

from allelefounder.accounts.models import AuditEvent, Membership, Organization, User
from allelefounder.evidence.models import (
    IndividualSource,
    SampleSourceAssignment,
    SourceFile,
    TargetGenotypeEvidence,
)
from allelefounder.snapshots.compiler import compile_study_inputs
from allelefounder.snapshots.models import StudySnapshot
from allelefounder.snapshots.services import (
    SnapshotIntegrityError,
    SnapshotOutdated,
    approve_snapshot,
    prepare_snapshot_candidate,
    read_snapshot_artifact,
)
from allelefounder.studies.models import (
    BiologicalSample,
    Family,
    Individual,
    Study,
    TargetVariant,
)

SYNTHETIC_ACPA = (
    b"# Array Type Name: CytoScan 750K Accel Array\n"
    b"# UCSC Genomic Version: hg38\n"
    b"Probe Set ID\tForward Strand Base Calls\tdbSNP RS ID\tChromosome\t"
    b"Chromosomal Position\n"
    b"probe-001\tAA\trs000001\t1\t123\n"
)


class SnapshotServiceTests(TestCase):
    def setUp(self) -> None:
        self.organization = Organization.objects.create(name="Laboratoire Alpha")
        self.user = User.objects.create_user(
            "snapshot@example.test", "long-test-password-2026"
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
            code="SYNTH-FREEZE",
            name="Gel synthétique",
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
        )
        family = Family.objects.create(study=self.study, family_code="FAM-01")
        self.individual = Individual.objects.create(
            study=self.study,
            family=family,
            individual_code="IND-01",
            sample_id="SAMPLE-01",
            group_label="GROUP-A",
        )
        self.evidence_root = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(override_settings(EVIDENCE_STORAGE_ROOT=self.evidence_root))
        storage_key = "managed/synthetic/source.blob"
        stored_source = Path(self.evidence_root, storage_key)
        stored_source.parent.mkdir(parents=True)
        stored_source.write_bytes(SYNTHETIC_ACPA)
        source_sha256 = hashlib.sha256(SYNTHETIC_ACPA).hexdigest()
        source = SourceFile.objects.create(
            organization=self.organization,
            study=self.study,
            original_name="synthetic.tsv",
            storage_key=storage_key,
            sha256=source_sha256,
            size_bytes=len(SYNTHETIC_ACPA),
            status=SourceFile.Status.VALIDATED,
            scan_status=SourceFile.ScanStatus.SIMULATED_CLEAN,
            qualification_status=(SourceFile.QualificationStatus.ACCEPTED_FOR_SNAPSHOT),
            qualification_version="acpa-structure-v1",
            array_type="CytoScan 750K Accel Array",
            genomic_build="hg38",
            row_count=1,
            materialized_sha256=source_sha256,
            materialized_size_bytes=len(SYNTHETIC_ACPA),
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
            measurement_method="sanger",
            verification_status=TargetGenotypeEvidence.VerificationStatus.CONFIRMED,
            recorded_by=self.user,
        )

    def _prepare(self, root: str) -> StudySnapshot:
        result = compile_study_inputs(self.study)
        with override_settings(
            EVIDENCE_STORAGE_ROOT=self.evidence_root,
            SNAPSHOT_STORAGE_ROOT=root,
        ):
            return prepare_snapshot_candidate(
                organization=self.organization,
                study=self.study,
                actor=self.user,
                expected_revision=self.study.revision,
                reviewed_digest=result.review_digest,
            )

    def _activate(self, organization: Organization | None = None) -> None:
        active = organization or self.organization
        self.client.force_login(self.user)
        session = self.client.session
        session["active_organization"] = str(active.public_id)
        session.save()

    def test_candidate_is_stored_then_approved_immutably(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            snapshot = self._prepare(root)

            self.assertEqual(snapshot.status, StudySnapshot.Status.CANDIDATE)
            self.assertEqual(snapshot.artifacts.count(), 6)
            self.assertEqual(snapshot.source_references.count(), 1)
            materialized = snapshot.source_references.get()
            self.assertEqual(
                snapshot.artifacts.get(name=materialized.internal_name).sha256,
                hashlib.sha256(SYNTHETIC_ACPA).hexdigest(),
            )
            manifest = snapshot.artifacts.get(name="snapshot.manifest.json")
            with override_settings(SNAPSHOT_STORAGE_ROOT=root):
                manifest_payload = json.loads(read_snapshot_artifact(manifest))
                self.assertEqual(
                    manifest_payload["sources"][0]["original"]["sha256"],
                    hashlib.sha256(SYNTHETIC_ACPA).hexdigest(),
                )
                self.assertEqual(
                    manifest_payload["sources"][0]["materialized"]["sha256"],
                    hashlib.sha256(SYNTHETIC_ACPA).hexdigest(),
                )
                self.assertIn(
                    materialized.internal_name,
                    {item["name"] for item in manifest_payload["files"]},
                )
                approved = approve_snapshot(
                    organization=self.organization,
                    snapshot=snapshot,
                    actor=self.user,
                    expected_revision=self.study.revision,
                    reviewed_digest=snapshot.review_digest,
                )

            self.assertEqual(approved.status, StudySnapshot.Status.APPROVED)
            self.assertTrue(
                AuditEvent.objects.filter(
                    target_id=str(snapshot.public_id), action="snapshot.approved"
                ).exists()
            )
            approved.review_digest = "b" * 64
            with self.assertRaises(ValidationError):
                approved.save()
            artifact = approved.artifacts.get(name="samples.tsv")
            artifact.sha256 = "c" * 64
            with self.assertRaises(ValidationError):
                artifact.save()
            source = approved.source_references.get()
            with self.assertRaises(ValidationError):
                source.delete()

    def test_duplicate_preparation_reuses_same_candidate(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            first = self._prepare(root)
            second = self._prepare(root)

        self.assertEqual(first.pk, second.pk)
        self.assertEqual(StudySnapshot.objects.count(), 1)

    def test_changed_study_cannot_approve_previous_candidate(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            snapshot = self._prepare(root)
            self.study.revision += 1
            self.study.save(update_fields=("revision", "updated_at"))
            with (
                override_settings(SNAPSHOT_STORAGE_ROOT=root),
                self.assertRaises(SnapshotOutdated),
            ):
                approve_snapshot(
                    organization=self.organization,
                    snapshot=snapshot,
                    actor=self.user,
                    expected_revision=snapshot.study_revision,
                    reviewed_digest=snapshot.review_digest,
                )

        snapshot.refresh_from_db()
        self.assertEqual(snapshot.status, StudySnapshot.Status.CANDIDATE)

    def test_tampered_artifact_cannot_be_approved(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            snapshot = self._prepare(root)
            artifact = snapshot.artifacts.get(name="samples.tsv")
            Path(root, artifact.storage_key).write_bytes(b"tampered")
            with (
                override_settings(SNAPSHOT_STORAGE_ROOT=root),
                self.assertRaises(SnapshotIntegrityError),
            ):
                approve_snapshot(
                    organization=self.organization,
                    snapshot=snapshot,
                    actor=self.user,
                    expected_revision=self.study.revision,
                    reviewed_digest=snapshot.review_digest,
                )

    def test_tampered_materialized_source_cannot_be_approved(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            snapshot = self._prepare(root)
            source = snapshot.source_references.get()
            artifact = snapshot.artifacts.get(name=source.internal_name)
            Path(root, artifact.storage_key).write_bytes(b"tampered")
            with (
                override_settings(SNAPSHOT_STORAGE_ROOT=root),
                self.assertRaises(SnapshotIntegrityError),
            ):
                approve_snapshot(
                    organization=self.organization,
                    snapshot=snapshot,
                    actor=self.user,
                    expected_revision=self.study.revision,
                    reviewed_digest=snapshot.review_digest,
                )

        snapshot.refresh_from_db()
        self.assertEqual(snapshot.status, StudySnapshot.Status.CANDIDATE)

    def test_source_changed_after_preparation_cannot_be_approved(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            snapshot = self._prepare(root)
            source = snapshot.source_references.get().source_file
            Path(self.evidence_root, source.storage_key).write_bytes(b"tampered")
            with (
                override_settings(
                    EVIDENCE_STORAGE_ROOT=self.evidence_root,
                    SNAPSHOT_STORAGE_ROOT=root,
                ),
                self.assertRaises(SnapshotOutdated),
            ):
                approve_snapshot(
                    organization=self.organization,
                    snapshot=snapshot,
                    actor=self.user,
                    expected_revision=self.study.revision,
                    reviewed_digest=snapshot.review_digest,
                )

        snapshot.refresh_from_db()
        self.assertEqual(snapshot.status, StudySnapshot.Status.CANDIDATE)

    @override_settings(SNAPSHOT_STORAGE_ROOT=None)
    def test_unavailable_storage_prevents_preparation(self) -> None:
        result = compile_study_inputs(self.study)

        with self.assertRaises(SnapshotIntegrityError):
            prepare_snapshot_candidate(
                organization=self.organization,
                study=self.study,
                actor=self.user,
                expected_revision=self.study.revision,
                reviewed_digest=result.review_digest,
            )

    def test_snapshot_views_are_isolated_by_organization(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            snapshot = self._prepare(root)
            other = Organization.objects.create(name="Laboratoire Beta")
            Membership.objects.create(
                user=self.user,
                organization=other,
                role=Membership.Role.ANALYST,
            )
            self._activate(other)
            with override_settings(SNAPSHOT_STORAGE_ROOT=root):
                detail = self.client.get(
                    reverse("snapshots:detail", args=(snapshot.public_id,))
                )
                download = self.client.get(
                    reverse(
                        "snapshots:download-artifact",
                        args=(snapshot.public_id, "samples.tsv"),
                    )
                )

        self.assertEqual(detail.status_code, 404)
        self.assertEqual(download.status_code, 404)

    def test_user_can_prepare_and_approve_from_review_pages(self) -> None:
        result = compile_study_inputs(self.study)
        self._activate()
        with (
            tempfile.TemporaryDirectory() as root,
            override_settings(
                EVIDENCE_STORAGE_ROOT=self.evidence_root,
                SNAPSHOT_STORAGE_ROOT=root,
            ),
        ):
            prepared = self.client.post(
                reverse("snapshots:prepare", args=(self.study.public_id,)),
                {
                    "revision": self.study.revision,
                    "review_digest": result.review_digest,
                },
            )
            snapshot = StudySnapshot.objects.get()
            detail = self.client.get(
                reverse("snapshots:detail", args=(snapshot.public_id,))
            )
            approved = self.client.post(
                reverse("snapshots:approve", args=(snapshot.public_id,)),
                {
                    "revision": snapshot.study_revision,
                    "review_digest": snapshot.review_digest,
                },
            )

        self.assertRedirects(
            prepared, reverse("snapshots:detail", args=(snapshot.public_id,))
        )
        self.assertContains(detail, "Approuver cet instantané")
        self.assertRedirects(
            approved, reverse("snapshots:detail", args=(snapshot.public_id,))
        )
        snapshot.refresh_from_db()
        self.assertEqual(snapshot.status, StudySnapshot.Status.APPROVED)

    def test_reader_cannot_prepare_snapshot(self) -> None:
        Membership.objects.filter(
            user=self.user, organization=self.organization
        ).update(role=Membership.Role.READER)
        result = compile_study_inputs(self.study)
        self._activate()

        response = self.client.post(
            reverse("snapshots:prepare", args=(self.study.public_id,)),
            {
                "revision": self.study.revision,
                "review_digest": result.review_digest,
            },
        )

        self.assertRedirects(
            response, reverse("permission-denied"), target_status_code=403
        )
        self.assertFalse(StudySnapshot.objects.exists())
