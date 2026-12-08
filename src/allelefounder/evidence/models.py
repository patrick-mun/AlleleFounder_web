"""Métadonnées des sources et preuves, sans blob génétique en base."""

from __future__ import annotations

import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

from allelefounder.accounts.models import Organization
from allelefounder.studies.models import Individual, Study, stable_identifier


class SourceFile(models.Model):
    """Référence versionnée vers une source génétique stockée hors de Django."""

    class StorageBackend(models.TextChoices):
        LEGACY_UPLOAD = "LEGACY_UPLOAD", "Ancien dépôt local"
        MANAGED_UPLOAD = "MANAGED_UPLOAD", "Stockage géré par AlleleFounder"
        INSTITUTIONAL_ACPA = "INSTITUTIONAL_ACPA", "Ancienne référence institutionnelle"

    class Status(models.TextChoices):
        QUARANTINED = "QUARANTINED", "En quarantaine"
        REFERENCED = "REFERENCED", "Référence vérifiée"
        VALIDATED = "VALIDATED", "Validé techniquement"
        REJECTED = "REJECTED", "Rejeté"
        UNAVAILABLE = "UNAVAILABLE", "Indisponible"

    class ScanStatus(models.TextChoices):
        PENDING = "PENDING", "En attente"
        REFERENCE_VERIFIED = "REFERENCE_VERIFIED", "Référence et empreinte vérifiées"
        SIMULATED_CLEAN = "SIMULATED_CLEAN", "Scan simulé sans alerte"
        FAILED = "FAILED", "Échec du contrôle"

    class DetectedFormat(models.TextChoices):
        DELIMITED_TEXT = "DELIMITED_TEXT", "Texte délimité"

    public_id = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    organization = models.ForeignKey(
        Organization, on_delete=models.PROTECT, related_name="source_files"
    )
    study = models.ForeignKey(
        Study, on_delete=models.CASCADE, related_name="source_files"
    )
    original_name = models.CharField("nom affiché", max_length=180)
    storage_backend = models.CharField(
        "stockage",
        max_length=32,
        choices=StorageBackend.choices,
        default=StorageBackend.MANAGED_UPLOAD,
    )
    storage_key = models.CharField(
        "clé de stockage", max_length=500, blank=True, null=True
    )
    sha256 = models.CharField(max_length=64, blank=True)
    size_bytes = models.PositiveBigIntegerField("taille en octets", default=0)
    declared_content_type = models.CharField(max_length=120, blank=True)
    detected_format = models.CharField(
        max_length=32, choices=DetectedFormat.choices, blank=True
    )
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.QUARANTINED
    )
    scan_status = models.CharField(
        max_length=24, choices=ScanStatus.choices, default=ScanStatus.PENDING
    )
    error_code = models.CharField(max_length=60, blank=True)
    suggested_individual = models.ForeignKey(
        Individual,
        on_delete=models.SET_NULL,
        related_name="suggested_source_files",
        blank=True,
        null=True,
    )
    registered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="registered_source_files",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    validated_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ("-created_at",)
        indexes = [models.Index(fields=("organization", "study", "status"))]
        constraints = [
            models.UniqueConstraint(
                fields=(
                    "organization",
                    "study",
                    "storage_backend",
                    "storage_key",
                    "sha256",
                ),
                name="unique_source_version_per_study",
            )
        ]

    def clean(self) -> None:
        errors: dict[str, str] = {}
        if self.study_id and self.organization_id != self.study.organization_id:
            errors["organization"] = "L’organisation doit être celle de l’étude."
        if (
            self.suggested_individual_id
            and self.suggested_individual.study_id != self.study_id
        ):
            errors["suggested_individual"] = (
                "L’individu suggéré doit appartenir à cette étude."
            )
        if self.status in {self.Status.REFERENCED, self.Status.VALIDATED} and (
            not self.storage_key or not self.sha256 or self.size_bytes < 1
        ):
            errors["status"] = "Une source validée doit posséder son empreinte."
        if errors:
            raise ValidationError(errors)

    def __str__(self) -> str:
        return self.original_name


class IndividualSource(models.Model):
    """Association confirmée entre un individu et une source validée."""

    class AssignmentMethod(models.TextChoices):
        MANUAL = "MANUAL", "Sélection manuelle"
        CATALOG_SELECTION = (
            "CATALOG_SELECTION",
            "Sélection dans le stockage institutionnel",
        )
        SUGGESTION_CONFIRMED = (
            "SUGGESTION_CONFIRMED",
            "Suggestion confirmée manuellement",
        )

    public_id = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    organization = models.ForeignKey(
        Organization, on_delete=models.PROTECT, related_name="individual_sources"
    )
    study = models.ForeignKey(
        Study, on_delete=models.CASCADE, related_name="individual_sources"
    )
    individual = models.ForeignKey(
        Individual, on_delete=models.CASCADE, related_name="source_links"
    )
    source_file = models.ForeignKey(
        SourceFile, on_delete=models.PROTECT, related_name="individual_links"
    )
    assignment_method = models.CharField(
        max_length=32, choices=AssignmentMethod.choices
    )
    is_active = models.BooleanField(default=True)
    confirmed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="confirmed_individual_sources",
    )
    confirmed_at = models.DateTimeField(auto_now_add=True)
    deactivated_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ("individual__family__family_code", "individual__individual_code")
        constraints = [
            models.UniqueConstraint(
                fields=("individual",),
                condition=Q(is_active=True),
                name="unique_active_source_per_individual",
            ),
            models.UniqueConstraint(
                fields=("source_file",),
                condition=Q(is_active=True),
                name="unique_active_assignment_per_source",
            ),
        ]

    def clean(self) -> None:
        errors: dict[str, str] = {}
        if self.study_id and self.organization_id != self.study.organization_id:
            errors["organization"] = "L’organisation doit être celle de l’étude."
        if self.individual_id and self.individual.study_id != self.study_id:
            errors["individual"] = "L’individu doit appartenir à cette étude."
        if self.source_file_id:
            if self.source_file.study_id != self.study_id:
                errors["source_file"] = "La source doit appartenir à cette étude."
            elif self.source_file.status not in {
                SourceFile.Status.REFERENCED,
                SourceFile.Status.VALIDATED,
            }:
                errors["source_file"] = "La source doit être vérifiée techniquement."
        if errors:
            raise ValidationError(errors)


class TargetGenotypeEvidence(models.Model):
    """Version d'une preuve explicite du génotype cible d'un individu."""

    class VerificationStatus(models.TextChoices):
        DECLARED = "DECLARED", "Déclaré"
        CONFIRMED = "CONFIRMED", "Confirmé"

    public_id = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    organization = models.ForeignKey(
        Organization, on_delete=models.PROTECT, related_name="genotype_evidence"
    )
    study = models.ForeignKey(
        Study, on_delete=models.CASCADE, related_name="genotype_evidence"
    )
    individual = models.ForeignKey(
        Individual, on_delete=models.CASCADE, related_name="genotype_evidence"
    )
    individual_source = models.ForeignKey(
        IndividualSource,
        on_delete=models.PROTECT,
        related_name="genotype_evidence",
    )
    version = models.PositiveIntegerField(default=1)
    genotype = models.CharField(max_length=401)
    genotype_source = models.CharField(max_length=120, validators=[stable_identifier])
    measurement_method = models.CharField(
        max_length=120, validators=[stable_identifier]
    )
    verification_status = models.CharField(
        max_length=16,
        choices=VerificationStatus.choices,
        default=VerificationStatus.DECLARED,
    )
    is_active = models.BooleanField(default=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="recorded_genotype_evidence",
    )
    recorded_at = models.DateTimeField(auto_now_add=True)
    deactivated_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ("individual__family__family_code", "individual__individual_code")
        constraints = [
            models.UniqueConstraint(
                fields=("individual",),
                condition=Q(is_active=True),
                name="unique_active_genotype_per_individual",
            ),
            models.UniqueConstraint(
                fields=("individual", "version"),
                name="unique_genotype_version_per_individual",
            ),
        ]

    def clean(self) -> None:
        errors: dict[str, str] = {}
        if self.study_id and self.organization_id != self.study.organization_id:
            errors["organization"] = "L’organisation doit être celle de l’étude."
        if self.individual_id and self.individual.study_id != self.study_id:
            errors["individual"] = "L’individu doit appartenir à cette étude."
        if self.individual_source_id:
            if self.individual_source.individual_id != self.individual_id:
                errors["individual_source"] = (
                    "La preuve doit référencer la source active de cet individu."
                )
            elif not self.individual_source.is_active:
                errors["individual_source"] = "La source associée n’est plus active."
            elif self.individual_source.study_id != self.study_id:
                errors["individual_source"] = "La source doit appartenir à cette étude."
        if errors:
            raise ValidationError(errors)
