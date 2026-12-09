"""Métadonnées des sources et preuves, sans blob génétique en base."""

from __future__ import annotations

import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone

from allelefounder.accounts.models import Organization
from allelefounder.studies.models import (
    BiologicalSample,
    Individual,
    SampleExternalIdentifier,
    Study,
    stable_identifier,
)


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

    class QualificationStatus(models.TextChoices):
        UPLOADED = "UPLOADED", "Téléversé"
        STORAGE_VERIFIED = "STORAGE_VERIFIED", "Stockage vérifié"
        SECURITY_SCANNED = "SECURITY_SCANNED", "Contrôle de sécurité effectué"
        FORMAT_RECOGNIZED = "FORMAT_RECOGNIZED", "Format reconnu"
        CONTENT_PARSED = "CONTENT_PARSED", "Contenu ACPA lu"
        SAMPLE_CONSISTENT = "SAMPLE_CONSISTENT", "Affectation cohérente"
        ACCEPTED_FOR_SNAPSHOT = (
            "ACCEPTED_FOR_SNAPSHOT",
            "Accepté pour un instantané",
        )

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
    qualification_status = models.CharField(
        max_length=32,
        choices=QualificationStatus.choices,
        default=QualificationStatus.UPLOADED,
    )
    qualification_version = models.CharField(max_length=32, blank=True)
    array_type = models.CharField(max_length=120, blank=True)
    genomic_build = models.CharField(max_length=32, blank=True)
    row_count = models.PositiveBigIntegerField(blank=True, null=True)
    materialized_sha256 = models.CharField(max_length=64, blank=True)
    materialized_size_bytes = models.PositiveBigIntegerField(default=0)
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
    qualified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="qualified_source_files",
        blank=True,
        null=True,
    )
    qualified_at = models.DateTimeField(blank=True, null=True)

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
        if (
            self.qualification_status == self.QualificationStatus.ACCEPTED_FOR_SNAPSHOT
            and (
                not self.qualification_version
                or not self.array_type
                or not self.genomic_build
                or self.row_count is None
                or self.row_count < 1
                or not self.materialized_sha256
                or self.materialized_size_bytes < 1
                or self.qualified_by_id is None
                or self.qualified_at is None
            )
        ):
            errors["qualification_status"] = (
                "Une source acceptée doit conserver sa qualification complète."
            )
        if errors:
            raise ValidationError(errors)

    @property
    def is_accepted_for_snapshot(self) -> bool:
        """Indique si le contenu ACPA peut alimenter un nouveau gel."""
        return bool(
            self.status == self.Status.VALIDATED
            and self.qualification_status
            == self.QualificationStatus.ACCEPTED_FOR_SNAPSHOT
        )

    def __str__(self) -> str:
        return self.original_name


class SourceQualificationEvent(models.Model):
    """Trace append-only d'une étape de qualification, sans donnée génétique."""

    class Outcome(models.TextChoices):
        PASSED = "PASSED", "Réussi"
        FAILED = "FAILED", "Échoué"

    organization = models.ForeignKey(
        Organization,
        on_delete=models.PROTECT,
        related_name="source_qualification_events",
    )
    study = models.ForeignKey(
        Study,
        on_delete=models.CASCADE,
        related_name="source_qualification_events",
    )
    source_file = models.ForeignKey(
        SourceFile,
        on_delete=models.PROTECT,
        related_name="qualification_events",
    )
    stage = models.CharField(
        max_length=32, choices=SourceFile.QualificationStatus.choices
    )
    outcome = models.CharField(max_length=8, choices=Outcome.choices)
    diagnostic_code = models.CharField(max_length=60, blank=True)
    safe_message = models.CharField(max_length=240)
    observed_sha256 = models.CharField(max_length=64, blank=True)
    observed_size_bytes = models.PositiveBigIntegerField(blank=True, null=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="source_qualification_events",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("created_at", "pk")
        indexes = [
            models.Index(
                fields=("organization", "study", "created_at"),
                name="ev_sq_org_study_created_idx",
            )
        ]

    def clean(self) -> None:
        errors: dict[str, str] = {}
        if self.study_id and self.organization_id != self.study.organization_id:
            errors["organization"] = "L’organisation doit être celle de l’étude."
        if self.source_file_id:
            if self.source_file.study_id != self.study_id:
                errors["source_file"] = "La source doit appartenir à cette étude."
            elif self.source_file.organization_id != self.organization_id:
                errors["source_file"] = (
                    "La source doit appartenir à cette organisation."
                )
        if self.outcome == self.Outcome.FAILED and not self.diagnostic_code:
            errors["diagnostic_code"] = "Un échec doit posséder un code stable."
        if errors:
            raise ValidationError(errors)

    def save(self, *args: object, **kwargs: object) -> None:
        if self.pk:
            raise ValidationError("Un événement de qualification est immuable.")
        super().save(*args, **kwargs)

    def delete(self, *args: object, **kwargs: object) -> tuple[int, dict[str, int]]:
        raise ValidationError(
            "Un événement de qualification ne peut pas être supprimé."
        )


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


class SampleSourceAssignment(models.Model):
    """Rapprochement versionné entre un échantillon et une source stockée."""

    class Status(models.TextChoices):
        UNASSIGNED = "UNASSIGNED", "Non associé"
        PENDING_CONFIRMATION = "PENDING_CONFIRMATION", "À confirmer"
        CONFIRMED = "CONFIRMED", "Confirmé"
        CONFLICT = "CONFLICT", "Conflit"

    class AssignmentMethod(models.TextChoices):
        MANUAL = "MANUAL", "Sélection manuelle"
        SAMPLE_PRESELECTED = (
            "SAMPLE_PRESELECTED",
            "Échantillon présélectionné",
        )
        EXTERNAL_IDENTIFIER = (
            "EXTERNAL_IDENTIFIER",
            "Référence externe détectée",
        )
        LEGACY_MIGRATION = "LEGACY_MIGRATION", "Lien historique repris"

    class DeactivationReason(models.TextChoices):
        REPLACED = "REPLACED", "Remplacée"
        WITHDRAWN = "WITHDRAWN", "Retirée"
        DUPLICATE = "DUPLICATE", "Contenu dupliqué"
        OBSOLETE = "OBSOLETE", "Devenue obsolète"

    class ConflictCode(models.TextChoices):
        DUPLICATE_CONTENT = "DUPLICATE_CONTENT", "Contenu dupliqué"
        MULTIPLE_EXTERNAL_MATCHES = (
            "MULTIPLE_EXTERNAL_MATCHES",
            "Plusieurs références externes correspondent",
        )
        SOURCE_ALREADY_ASSIGNED = (
            "SOURCE_ALREADY_ASSIGNED",
            "Source déjà affectée",
        )

    public_id = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    organization = models.ForeignKey(
        Organization,
        on_delete=models.PROTECT,
        related_name="sample_source_assignments",
    )
    study = models.ForeignKey(
        Study,
        on_delete=models.CASCADE,
        related_name="sample_source_assignments",
    )
    sample = models.ForeignKey(
        BiologicalSample,
        on_delete=models.PROTECT,
        related_name="source_assignments",
        blank=True,
        null=True,
    )
    source_file = models.ForeignKey(
        SourceFile,
        on_delete=models.PROTECT,
        related_name="sample_assignments",
    )
    status = models.CharField(max_length=24, choices=Status.choices)
    assignment_method = models.CharField(
        max_length=32, choices=AssignmentMethod.choices
    )
    matched_external_identifier = models.ForeignKey(
        SampleExternalIdentifier,
        on_delete=models.PROTECT,
        related_name="source_assignment_proposals",
        blank=True,
        null=True,
    )
    conflict_code = models.CharField(
        max_length=40, choices=ConflictCode.choices, blank=True
    )
    is_active = models.BooleanField(default=True)
    proposed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="proposed_sample_source_assignments",
    )
    proposed_at = models.DateTimeField(default=timezone.now)
    confirmed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="confirmed_sample_source_assignments",
        blank=True,
        null=True,
    )
    confirmed_at = models.DateTimeField(blank=True, null=True)
    supersedes = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        related_name="replacements",
        blank=True,
        null=True,
    )
    deactivated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="deactivated_sample_source_assignments",
        blank=True,
        null=True,
    )
    deactivated_at = models.DateTimeField(blank=True, null=True)
    deactivation_reason = models.CharField(
        max_length=16, choices=DeactivationReason.choices, blank=True
    )

    class Meta:
        ordering = ("source_file__original_name", "proposed_at")
        indexes = [
            models.Index(fields=("organization", "study", "status", "is_active")),
            models.Index(fields=("sample", "status", "is_active")),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=("source_file",),
                condition=Q(is_active=True),
                name="unique_active_sample_assignment_per_source",
            ),
            models.UniqueConstraint(
                fields=("sample",),
                condition=Q(is_active=True, status="CONFIRMED"),
                name="unique_confirmed_source_per_sample",
            ),
            models.CheckConstraint(
                condition=(
                    Q(status="UNASSIGNED", sample__isnull=True)
                    | Q(status="CONFLICT")
                    | Q(sample__isnull=False)
                ),
                name="sample_required_for_assignment_state",
            ),
        ]

    @property
    def is_usable(self) -> bool:
        """Indique si ce lien confirmé peut alimenter les contrats courants."""
        return bool(
            self.is_active
            and self.status == self.Status.CONFIRMED
            and self.sample_id
            and self.sample.is_active
            and self.source_file.status
            in {SourceFile.Status.REFERENCED, SourceFile.Status.VALIDATED}
            and self.source_file.is_accepted_for_snapshot
        )

    @property
    def obsolescence_reason(self) -> str:
        """Signale une affectation dont une entrée de référence n'est plus active."""
        if not self.is_active:
            return self.get_deactivation_reason_display()
        if self.sample_id and not self.sample.is_active:
            return "Échantillon désactivé"
        if self.source_file.status not in {
            SourceFile.Status.REFERENCED,
            SourceFile.Status.VALIDATED,
        }:
            return "Source devenue indisponible"
        if (
            self.status == self.Status.CONFIRMED
            and not self.source_file.is_accepted_for_snapshot
        ):
            return "Qualification ACPA incomplète"
        if (
            self.status == self.Status.PENDING_CONFIRMATION
            and self.matched_external_identifier_id
            and not self.matched_external_identifier.is_active
        ):
            return "Référence externe devenue inactive"
        return ""

    def clean(self) -> None:
        errors: dict[str, str] = {}
        if self.study_id and self.organization_id != self.study.organization_id:
            errors["organization"] = "L’organisation doit être celle de l’étude."
        if self.source_file_id:
            if self.source_file.study_id != self.study_id:
                errors["source_file"] = "La source doit appartenir à cette étude."
            elif self.source_file.organization_id != self.organization_id:
                errors["source_file"] = (
                    "La source doit appartenir à cette organisation."
                )
        if self.sample_id:
            if self.sample.study_id != self.study_id:
                errors["sample"] = "L’échantillon doit appartenir à cette étude."
            elif self.sample.organization_id != self.organization_id:
                errors["sample"] = "L’échantillon doit appartenir à cette organisation."
        if self.matched_external_identifier_id:
            reference = self.matched_external_identifier
            if reference.study_id != self.study_id:
                errors["matched_external_identifier"] = (
                    "La référence externe doit appartenir à cette étude."
                )
            elif self.sample_id and reference.sample_id != self.sample_id:
                errors["matched_external_identifier"] = (
                    "La référence externe doit décrire l’échantillon proposé."
                )
        if self.status == self.Status.UNASSIGNED and self.sample_id:
            errors["sample"] = (
                "Un rapprochement non associé ne cible aucun échantillon."
            )
        if (
            self.status in {self.Status.PENDING_CONFIRMATION, self.Status.CONFIRMED}
            and not self.sample_id
        ):
            errors["sample"] = "Choisissez un échantillon pour ce rapprochement."
        if self.status == self.Status.CONFIRMED and (
            self.confirmed_by_id is None or self.confirmed_at is None
        ):
            errors["status"] = "Une confirmation humaine datée est obligatoire."
        if self.status != self.Status.CONFLICT and self.conflict_code:
            errors["conflict_code"] = "Ce code est réservé aux conflits."
        if self.is_active and (
            self.deactivated_at or self.deactivated_by_id or self.deactivation_reason
        ):
            errors["is_active"] = "Une affectation active ne peut pas être désactivée."
        if not self.is_active and (
            self.deactivated_at is None
            or self.deactivated_by_id is None
            or not self.deactivation_reason
        ):
            errors["is_active"] = "La désactivation doit être datée et justifiée."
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
