"""Métadonnées immuables des entrées approuvées, sans contenu génétique en base."""

from __future__ import annotations

import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

from allelefounder.accounts.models import Organization
from allelefounder.evidence.models import SampleSourceAssignment, SourceFile
from allelefounder.studies.models import BiologicalSample, Individual, Study


class StudySnapshot(models.Model):
    """Version gelée des contrats d'entrée d'une révision d'étude."""

    class Status(models.TextChoices):
        CANDIDATE = "CANDIDATE", "À approuver"
        APPROVED = "APPROVED", "Approuvé"

    class ValidationStatus(models.TextChoices):
        SIMULATED_VALID = "SIMULATED_VALID", "Validation locale simulée"

    public_id = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    organization = models.ForeignKey(
        Organization, on_delete=models.PROTECT, related_name="study_snapshots"
    )
    study = models.ForeignKey(Study, on_delete=models.PROTECT, related_name="snapshots")
    version = models.PositiveIntegerField()
    study_revision = models.PositiveIntegerField()
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.CANDIDATE
    )
    validation_status = models.CharField(
        max_length=24,
        choices=ValidationStatus.choices,
        default=ValidationStatus.SIMULATED_VALID,
    )
    review_digest = models.CharField(max_length=64)
    manifest_sha256 = models.CharField(max_length=64)
    storage_prefix = models.CharField(max_length=500)
    compiler_version = models.CharField(max_length=80)
    contract_version = models.CharField(max_length=32)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_study_snapshots",
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="approved_study_snapshots",
        blank=True,
        null=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    approved_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=("study", "version"), name="unique_snapshot_version_per_study"
            ),
            models.UniqueConstraint(
                fields=("study", "study_revision"),
                condition=Q(status="APPROVED"),
                name="unique_approved_snapshot_per_revision",
            ),
        ]
        indexes = [models.Index(fields=("organization", "status", "created_at"))]

    def clean(self) -> None:
        if self.study_id and self.organization_id != self.study.organization_id:
            raise ValidationError(
                {"organization": "L’organisation doit être celle de l’étude."}
            )
        if self.status == self.Status.APPROVED and (
            self.approved_by_id is None or self.approved_at is None
        ):
            raise ValidationError("Un instantané approuvé doit tracer son approbation.")

    def save(self, *args: object, **kwargs: object) -> None:
        if (
            self.pk
            and type(self)
            .objects.filter(pk=self.pk, status=self.Status.APPROVED)
            .exists()
        ):
            raise ValidationError("Un instantané approuvé est immuable.")
        super().save(*args, **kwargs)

    def delete(self, *args: object, **kwargs: object) -> tuple[int, dict[str, int]]:
        if self.status == self.Status.APPROVED:
            raise ValidationError("Un instantané approuvé ne peut pas être supprimé.")
        return super().delete(*args, **kwargs)


class SnapshotArtifact(models.Model):
    """Empreinte d'un fichier stocké hors de PostgreSQL."""

    snapshot = models.ForeignKey(
        StudySnapshot, on_delete=models.CASCADE, related_name="artifacts"
    )
    name = models.CharField(max_length=240)
    storage_key = models.CharField(max_length=500)
    sha256 = models.CharField(max_length=64)
    size_bytes = models.PositiveBigIntegerField()
    content_type = models.CharField(max_length=120)

    class Meta:
        ordering = ("name",)
        constraints = [
            models.UniqueConstraint(
                fields=("snapshot", "name"), name="unique_artifact_name_per_snapshot"
            )
        ]

    @property
    def is_source_materialization(self) -> bool:
        """Distingue les données génétiques réservées au worker isolé."""
        return self.name.startswith("sources/")

    def save(self, *args: object, **kwargs: object) -> None:
        if (
            self.snapshot_id
            and StudySnapshot.objects.filter(
                pk=self.snapshot_id, status=StudySnapshot.Status.APPROVED
            ).exists()
        ):
            raise ValidationError(
                "Les fichiers d’un instantané approuvé sont immuables."
            )
        super().save(*args, **kwargs)

    def delete(self, *args: object, **kwargs: object) -> tuple[int, dict[str, int]]:
        if StudySnapshot.objects.filter(
            pk=self.snapshot_id, status=StudySnapshot.Status.APPROVED
        ).exists():
            raise ValidationError(
                "Les fichiers d’un instantané approuvé sont immuables."
            )
        return super().delete(*args, **kwargs)


class SnapshotSource(models.Model):
    """Source ACPA épinglée sans recopier son contenu dans PostgreSQL."""

    snapshot = models.ForeignKey(
        StudySnapshot, on_delete=models.CASCADE, related_name="source_references"
    )
    individual = models.ForeignKey(Individual, on_delete=models.PROTECT)
    sample = models.ForeignKey(
        BiologicalSample,
        on_delete=models.PROTECT,
        blank=True,
        null=True,
    )
    source_file = models.ForeignKey(SourceFile, on_delete=models.PROTECT)
    assignment = models.ForeignKey(
        SampleSourceAssignment,
        on_delete=models.PROTECT,
        blank=True,
        null=True,
    )
    internal_name = models.CharField(max_length=240)
    sha256 = models.CharField(max_length=64)
    size_bytes = models.PositiveBigIntegerField()
    materialized_sha256 = models.CharField(max_length=64, blank=True)
    materialized_size_bytes = models.PositiveBigIntegerField(default=0)
    materialization_version = models.CharField(max_length=32, blank=True)

    class Meta:
        ordering = ("internal_name",)
        constraints = [
            models.UniqueConstraint(
                fields=("snapshot", "individual"),
                name="unique_snapshot_source_per_individual",
            ),
            models.UniqueConstraint(
                fields=("snapshot", "internal_name"),
                name="unique_internal_source_name_per_snapshot",
            ),
        ]

    def save(self, *args: object, **kwargs: object) -> None:
        if (
            self.snapshot_id
            and StudySnapshot.objects.filter(
                pk=self.snapshot_id, status=StudySnapshot.Status.APPROVED
            ).exists()
        ):
            raise ValidationError(
                "Les sources d’un instantané approuvé sont immuables."
            )
        super().save(*args, **kwargs)

    def delete(self, *args: object, **kwargs: object) -> tuple[int, dict[str, int]]:
        if StudySnapshot.objects.filter(
            pk=self.snapshot_id, status=StudySnapshot.Status.APPROVED
        ).exists():
            raise ValidationError(
                "Les sources d’un instantané approuvé sont immuables."
            )
        return super().delete(*args, **kwargs)
