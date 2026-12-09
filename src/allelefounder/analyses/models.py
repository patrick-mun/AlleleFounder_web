"""État durable des analyses simulées et de leur file transactionnelle."""

from __future__ import annotations

import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

from allelefounder.accounts.models import Organization
from allelefounder.snapshots.models import StudySnapshot
from allelefounder.studies.models import Study


class AnalysisRun(models.Model):
    """Intention d'analyse liée à un instantané approuvé et immuable."""

    class Status(models.TextChoices):
        QUEUED = "QUEUED", "En attente"
        RUNNING = "RUNNING", "En cours"
        SUCCEEDED = "SUCCEEDED", "Réussie"
        FAILED = "FAILED", "Échouée"
        BLOCKED = "BLOCKED", "Bloquée"

    class SimulationScenario(models.TextChoices):
        SUCCESS = "SUCCESS", "Succès simulé"
        FAILURE = "FAILURE", "Échec technique puis reprise"
        BLOCKED = "BLOCKED", "Blocage contractuel puis reprise"
        TIMEOUT = "TIMEOUT", "Délai dépassé puis reprise"

    public_id = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    organization = models.ForeignKey(
        Organization, on_delete=models.PROTECT, related_name="analysis_runs"
    )
    study = models.ForeignKey(
        Study, on_delete=models.PROTECT, related_name="analysis_runs"
    )
    snapshot = models.ForeignKey(
        StudySnapshot, on_delete=models.PROTECT, related_name="analysis_runs"
    )
    initiated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="initiated_analysis_runs",
    )
    launch_token = models.UUIDField()
    correlation_id = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.QUEUED
    )
    simulation_scenario = models.CharField(
        max_length=16,
        choices=SimulationScenario.choices,
        default=SimulationScenario.SUCCESS,
    )
    attempt_count = models.PositiveIntegerField(default=0)
    adapter_version = models.CharField(max_length=80, default="simulated-adapter/1")
    engine_package_version = models.CharField(max_length=80, default="simulated")
    engine_git_revision = models.CharField(max_length=64, default="not-executed")
    scientific_image_digest = models.CharField(max_length=160, default="not-executed")
    configuration_sha256 = models.CharField(max_length=64)
    error_code = models.CharField(max_length=80, blank=True)
    safe_diagnostic = models.TextField(max_length=600, blank=True)
    queued_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(blank=True, null=True)
    finished_at = models.DateTimeField(blank=True, null=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-queued_at",)
        constraints = [
            models.UniqueConstraint(
                fields=("organization", "launch_token"),
                name="unique_analysis_launch_token_per_organization",
            ),
            models.CheckConstraint(
                condition=Q(attempt_count__gte=0),
                name="analysis_attempt_count_nonnegative",
            ),
        ]
        indexes = [
            models.Index(fields=("organization", "status", "queued_at")),
            models.Index(fields=("study", "queued_at")),
        ]

    def clean(self) -> None:
        """Vérifie les frontières de tenant et l'approbation de l'entrée."""
        if self.study_id and self.organization_id != self.study.organization_id:
            raise ValidationError("L’étude doit appartenir à l’organisation du run.")
        if self.snapshot_id:
            if self.organization_id != self.snapshot.organization_id:
                raise ValidationError(
                    "L’instantané doit appartenir à l’organisation du run."
                )
            if self.study_id != self.snapshot.study_id:
                raise ValidationError("L’instantané doit appartenir à l’étude du run.")
            if self.snapshot.status != StudySnapshot.Status.APPROVED:
                raise ValidationError("Seul un instantané approuvé peut être lancé.")

    @property
    def can_resume(self) -> bool:
        """Indique si le contrat simulé autorise une nouvelle tentative."""
        return self.status in {self.Status.FAILED, self.Status.BLOCKED}


class AnalysisStep(models.Model):
    """État courant d'une étape stable du protocole simulé."""

    class Status(models.TextChoices):
        PENDING = "PENDING", "En attente"
        RUNNING = "RUNNING", "En cours"
        SUCCEEDED = "SUCCEEDED", "Réussie"
        FAILED = "FAILED", "Échouée"
        BLOCKED = "BLOCKED", "Bloquée"
        NOT_EVALUATED = "NOT_EVALUATED", "Non évaluée"

    analysis_run = models.ForeignKey(
        AnalysisRun, on_delete=models.CASCADE, related_name="steps"
    )
    engine_stage_id = models.CharField(max_length=80)
    position = models.PositiveSmallIntegerField()
    label = models.CharField(max_length=180)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PENDING
    )
    attempt_count = models.PositiveIntegerField(default=0)
    error_code = models.CharField(max_length=80, blank=True)
    safe_diagnostic = models.TextField(max_length=600, blank=True)
    started_at = models.DateTimeField(blank=True, null=True)
    finished_at = models.DateTimeField(blank=True, null=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("position",)
        constraints = [
            models.UniqueConstraint(
                fields=("analysis_run", "engine_stage_id"),
                name="unique_stage_per_analysis_run",
            ),
            models.UniqueConstraint(
                fields=("analysis_run", "position"),
                name="unique_stage_position_per_analysis_run",
            ),
        ]


class AnalysisAttempt(models.Model):
    """Historique immuable des livraisons réellement commencées par un worker."""

    class Status(models.TextChoices):
        RUNNING = "RUNNING", "En cours"
        SUCCEEDED = "SUCCEEDED", "Réussie"
        FAILED = "FAILED", "Échouée"
        BLOCKED = "BLOCKED", "Bloquée"

    analysis_run = models.ForeignKey(
        AnalysisRun, on_delete=models.CASCADE, related_name="attempts"
    )
    number = models.PositiveIntegerField()
    status = models.CharField(max_length=16, choices=Status.choices)
    worker_delivery_id = models.UUIDField(unique=True)
    error_code = models.CharField(max_length=80, blank=True)
    safe_diagnostic = models.TextField(max_length=600, blank=True)
    started_at = models.DateTimeField()
    finished_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ("number",)
        constraints = [
            models.UniqueConstraint(
                fields=("analysis_run", "number"),
                name="unique_attempt_number_per_analysis_run",
            )
        ]


class AnalysisTask(models.Model):
    """Message durable minimal, visible par le worker après commit seulement."""

    class Status(models.TextChoices):
        READY = "READY", "Prête"
        LEASED = "LEASED", "Réservée"
        COMPLETED = "COMPLETED", "Traitée"

    analysis_run = models.OneToOneField(
        AnalysisRun, on_delete=models.CASCADE, related_name="task"
    )
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.READY
    )
    available_at = models.DateTimeField()
    lease_token = models.UUIDField(blank=True, null=True)
    lease_expires_at = models.DateTimeField(blank=True, null=True)
    delivery_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("created_at",)
        indexes = [models.Index(fields=("status", "available_at"))]
