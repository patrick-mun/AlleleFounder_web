"""Services transactionnels de lancement, livraison et reprise des analyses."""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from allelefounder.accounts.models import AuditEvent, Organization, User
from allelefounder.snapshots.services import (
    SnapshotIntegrityError,
    read_snapshot_artifact,
)

from .models import (
    AnalysisAttempt,
    AnalysisRun,
    AnalysisStep,
    AnalysisTask,
    ResolvedAnalysisPlan,
)
from .simulated_adapter import SIMULATED_STAGES, interruption_for

logger = logging.getLogger(__name__)


class AnalysisLaunchError(Exception):
    """Erreur sûre empêchant la création d'un run."""


@dataclass(frozen=True)
class ClaimedAnalysisTask:
    """Bail opaque transmis uniquement dans le processus worker."""

    task_id: int
    analysis_run_id: int
    lease_token: uuid.UUID


@transaction.atomic
def launch_analysis(
    *,
    organization: Organization,
    resolved_plan: ResolvedAnalysisPlan,
    actor: User,
    launch_token: uuid.UUID,
    simulation_scenario: str,
) -> tuple[AnalysisRun, bool]:
    """Crée atomiquement le run et son message durable, ou réutilise le doublon."""
    locked_plan = (
        ResolvedAnalysisPlan.objects.select_for_update()
        .select_related("study", "snapshot", "engine_release")
        .filter(pk=resolved_plan.pk, organization=organization)
        .first()
    )
    if locked_plan is None:
        raise AnalysisLaunchError("Le plan résolu n’est pas accessible.")
    if locked_plan.status != ResolvedAnalysisPlan.Status.APPROVED:
        raise AnalysisLaunchError("Seul un plan résolu approuvé peut être lancé.")
    if simulation_scenario not in AnalysisRun.SimulationScenario.values:
        raise AnalysisLaunchError("Le scénario simulé est inconnu.")
    existing = AnalysisRun.objects.filter(
        organization=organization, launch_token=launch_token
    ).first()
    if existing is not None:
        if existing.resolved_plan_id != locked_plan.pk:
            raise AnalysisLaunchError("Cette clé de lancement a déjà été utilisée.")
        return existing, False

    run = AnalysisRun(
        organization=organization,
        study=locked_plan.study,
        snapshot=locked_plan.snapshot,
        resolved_plan=locked_plan,
        initiated_by=actor,
        launch_token=launch_token,
        simulation_scenario=simulation_scenario,
        adapter_version=locked_plan.engine_release.adapter_version,
        engine_package_version=locked_plan.engine_release.package_version,
        engine_git_revision=locked_plan.engine_release.source_revision,
        scientific_image_digest=(locked_plan.engine_release.scientific_image_digest),
        configuration_sha256=locked_plan.configuration_sha256,
    )
    run.full_clean()
    run.save()
    AnalysisStep.objects.bulk_create(
        [
            AnalysisStep(
                analysis_run=run,
                engine_stage_id=stage_id,
                position=position,
                label=label,
            )
            for position, (stage_id, label) in enumerate(SIMULATED_STAGES, start=1)
        ]
    )
    AnalysisTask.objects.create(
        analysis_run=run,
        status=AnalysisTask.Status.READY,
        available_at=timezone.now(),
    )
    _audit(run=run, actor=actor, action="analysis.queued")
    return run, True


@transaction.atomic
def request_analysis_resume(
    *, organization: Organization, analysis_run: AnalysisRun, actor: User
) -> AnalysisRun:
    """Réarme une seule tâche après un état explicitement reprenable."""
    run = (
        AnalysisRun.objects.select_for_update()
        .filter(pk=analysis_run.pk, organization=organization)
        .first()
    )
    if run is None:
        raise ValidationError("L’analyse n’est pas accessible.")
    if not run.can_resume:
        raise ValidationError("Cette analyse ne peut pas être reprise dans cet état.")
    task = AnalysisTask.objects.select_for_update().get(analysis_run=run)
    task.status = AnalysisTask.Status.READY
    task.available_at = timezone.now()
    task.lease_token = None
    task.lease_expires_at = None
    task.save(
        update_fields=(
            "status",
            "available_at",
            "lease_token",
            "lease_expires_at",
            "updated_at",
        )
    )
    run.status = AnalysisRun.Status.QUEUED
    run.error_code = ""
    run.safe_diagnostic = ""
    run.finished_at = None
    run.save(
        update_fields=(
            "status",
            "error_code",
            "safe_diagnostic",
            "finished_at",
            "updated_at",
        )
    )
    _audit(run=run, actor=actor, action="analysis.resume_requested")
    return run


@transaction.atomic
def claim_next_analysis_task() -> ClaimedAnalysisTask | None:
    """Récupère une livraison avec bail et remet en file les workers perdus."""
    now = timezone.now()
    AnalysisTask.objects.filter(
        status=AnalysisTask.Status.LEASED,
        lease_expires_at__lte=now,
    ).update(
        status=AnalysisTask.Status.READY,
        lease_token=None,
        lease_expires_at=None,
        available_at=now,
    )
    task = (
        AnalysisTask.objects.select_for_update(skip_locked=True)
        .filter(status=AnalysisTask.Status.READY, available_at__lte=now)
        .order_by("available_at", "pk")
        .first()
    )
    if task is None:
        return None
    lease_token = uuid.uuid4()
    task.status = AnalysisTask.Status.LEASED
    task.lease_token = lease_token
    task.lease_expires_at = now + timedelta(
        seconds=settings.ANALYSIS_TASK_LEASE_SECONDS
    )
    task.delivery_count += 1
    task.save(
        update_fields=(
            "status",
            "lease_token",
            "lease_expires_at",
            "delivery_count",
            "updated_at",
        )
    )
    return ClaimedAnalysisTask(
        task_id=task.pk,
        analysis_run_id=task.analysis_run_id,
        lease_token=lease_token,
    )


def execute_claimed_analysis_task(claim: ClaimedAnalysisTask) -> bool:
    """Exécute exclusivement l'adaptateur simulé après validation du bail."""
    attempt = _start_attempt(claim)
    if attempt is None:
        return False
    run = AnalysisRun.objects.select_related("snapshot", "resolved_plan").get(
        pk=claim.analysis_run_id
    )
    try:
        _verify_plan_integrity(run)
        _verify_snapshot_integrity(run)
        interruption = interruption_for(run, attempt.number)
        for stage_id, _label in SIMULATED_STAGES:
            if interruption is not None and interruption.stage_id == stage_id:
                _finish_step_with_interruption(
                    run=run,
                    stage_id=stage_id,
                    attempt_number=attempt.number,
                    step_status=interruption.step_status,
                    error_code=interruption.error_code,
                    safe_diagnostic=interruption.safe_diagnostic,
                )
                _mark_remaining_steps_not_evaluated(run, stage_id)
                _finish_attempt(
                    claim=claim,
                    attempt=attempt,
                    run_status=interruption.run_status,
                    error_code=interruption.error_code,
                    safe_diagnostic=interruption.safe_diagnostic,
                )
                return True
            _succeed_step(run, stage_id, attempt.number)
    except SnapshotIntegrityError:
        _finish_step_with_interruption(
            run=run,
            stage_id="snapshot-integrity",
            attempt_number=attempt.number,
            step_status=AnalysisStep.Status.FAILED,
            error_code="SNAPSHOT_INTEGRITY_UNAVAILABLE",
            safe_diagnostic=(
                "Le worker ne peut pas vérifier l’instantané approuvé. "
                "Aucune analyse scientifique n’a été exécutée."
            ),
        )
        _mark_remaining_steps_not_evaluated(run, "snapshot-integrity")
        _finish_attempt(
            claim=claim,
            attempt=attempt,
            run_status=AnalysisRun.Status.FAILED,
            error_code="SNAPSHOT_INTEGRITY_UNAVAILABLE",
            safe_diagnostic=(
                "Le stockage de l’instantané est indisponible ou son intégrité "
                "ne peut pas être confirmée."
            ),
        )
        return True
    except Exception as error:
        logger.exception(
            "analysis.worker_unexpected_error",
            extra={"analysis_run_id": str(run.public_id)},
        )
        _finish_attempt(
            claim=claim,
            attempt=attempt,
            run_status=AnalysisRun.Status.FAILED,
            error_code="WORKER_INTERNAL_ERROR",
            safe_diagnostic=(
                "Le worker simulé a rencontré une erreur interne. "
                "Utilisez l’identifiant de corrélation pour le support."
            ),
        )
        raise error
    _finish_attempt(
        claim=claim,
        attempt=attempt,
        run_status=AnalysisRun.Status.SUCCEEDED,
    )
    return True


@transaction.atomic
def _start_attempt(claim: ClaimedAnalysisTask) -> AnalysisAttempt | None:
    task = AnalysisTask.objects.select_for_update().filter(pk=claim.task_id).first()
    if (
        task is None
        or task.analysis_run_id != claim.analysis_run_id
        or task.status != AnalysisTask.Status.LEASED
        or task.lease_token != claim.lease_token
    ):
        return None
    run = AnalysisRun.objects.select_for_update().get(pk=claim.analysis_run_id)
    run.attempt_count += 1
    run.status = AnalysisRun.Status.RUNNING
    run.started_at = run.started_at or timezone.now()
    run.finished_at = None
    run.error_code = ""
    run.safe_diagnostic = ""
    run.save(
        update_fields=(
            "attempt_count",
            "status",
            "started_at",
            "finished_at",
            "error_code",
            "safe_diagnostic",
            "updated_at",
        )
    )
    AnalysisStep.objects.filter(analysis_run=run).update(
        status=AnalysisStep.Status.PENDING,
        error_code="",
        safe_diagnostic="",
        started_at=None,
        finished_at=None,
    )
    return AnalysisAttempt.objects.create(
        analysis_run=run,
        number=run.attempt_count,
        status=AnalysisAttempt.Status.RUNNING,
        worker_delivery_id=claim.lease_token,
        started_at=timezone.now(),
    )


def _verify_snapshot_integrity(run: AnalysisRun) -> None:
    artifacts = list(run.snapshot.artifacts.all())
    if not artifacts:
        raise SnapshotIntegrityError("Le manifest de l’instantané est absent.")
    for artifact in artifacts:
        read_snapshot_artifact(artifact)


def _verify_plan_integrity(run: AnalysisRun) -> None:
    plan = run.resolved_plan
    if (
        plan is None
        or plan.status != ResolvedAnalysisPlan.Status.APPROVED
        or plan.snapshot_id != run.snapshot_id
        or plan.configuration_sha256 != run.configuration_sha256
    ):
        raise SnapshotIntegrityError("Le plan résolu approuvé est indisponible.")


@transaction.atomic
def _succeed_step(run: AnalysisRun, stage_id: str, attempt_number: int) -> None:
    step = AnalysisStep.objects.select_for_update().get(
        analysis_run=run, engine_stage_id=stage_id
    )
    now = timezone.now()
    step.status = AnalysisStep.Status.SUCCEEDED
    step.attempt_count = attempt_number
    step.started_at = now
    step.finished_at = now
    step.error_code = ""
    step.safe_diagnostic = "Contrôle simulé terminé sans exécution scientifique."
    step.save(
        update_fields=(
            "status",
            "attempt_count",
            "started_at",
            "finished_at",
            "error_code",
            "safe_diagnostic",
            "updated_at",
        )
    )


@transaction.atomic
def _finish_step_with_interruption(
    *,
    run: AnalysisRun,
    stage_id: str,
    attempt_number: int,
    step_status: str,
    error_code: str,
    safe_diagnostic: str,
) -> None:
    step = AnalysisStep.objects.select_for_update().get(
        analysis_run=run, engine_stage_id=stage_id
    )
    now = timezone.now()
    step.status = step_status
    step.attempt_count = attempt_number
    step.started_at = now
    step.finished_at = now
    step.error_code = error_code
    step.safe_diagnostic = safe_diagnostic
    step.save(
        update_fields=(
            "status",
            "attempt_count",
            "started_at",
            "finished_at",
            "error_code",
            "safe_diagnostic",
            "updated_at",
        )
    )


def _mark_remaining_steps_not_evaluated(run: AnalysisRun, stage_id: str) -> None:
    failed_position = run.steps.get(engine_stage_id=stage_id).position
    run.steps.filter(position__gt=failed_position).update(
        status=AnalysisStep.Status.NOT_EVALUATED,
        error_code="UPSTREAM_NOT_COMPLETED",
        safe_diagnostic="Cette étape n’a pas été évaluée.",
        started_at=None,
        finished_at=None,
    )


@transaction.atomic
def _finish_attempt(
    *,
    claim: ClaimedAnalysisTask,
    attempt: AnalysisAttempt,
    run_status: str,
    error_code: str = "",
    safe_diagnostic: str = "",
) -> None:
    task = AnalysisTask.objects.select_for_update().get(pk=claim.task_id)
    if task.lease_token != claim.lease_token:
        return
    run = AnalysisRun.objects.select_for_update().get(pk=claim.analysis_run_id)
    now = timezone.now()
    run.status = run_status
    run.finished_at = now
    run.error_code = error_code
    run.safe_diagnostic = safe_diagnostic
    run.save(
        update_fields=(
            "status",
            "finished_at",
            "error_code",
            "safe_diagnostic",
            "updated_at",
        )
    )
    attempt.status = {
        AnalysisRun.Status.SUCCEEDED: AnalysisAttempt.Status.SUCCEEDED,
        AnalysisRun.Status.BLOCKED: AnalysisAttempt.Status.BLOCKED,
    }.get(run_status, AnalysisAttempt.Status.FAILED)
    attempt.error_code = error_code
    attempt.safe_diagnostic = safe_diagnostic
    attempt.finished_at = now
    attempt.save(
        update_fields=(
            "status",
            "error_code",
            "safe_diagnostic",
            "finished_at",
        )
    )
    task.status = AnalysisTask.Status.COMPLETED
    task.lease_token = None
    task.lease_expires_at = None
    task.save(update_fields=("status", "lease_token", "lease_expires_at", "updated_at"))
    _audit(run=run, actor=None, action=f"analysis.{run_status.lower()}")


def _audit(*, run: AnalysisRun, actor: User | None, action: str) -> None:
    AuditEvent.objects.create(
        organization=run.organization,
        actor=actor,
        action=action,
        target_type="analysis_run",
        target_id=str(run.public_id),
    )
