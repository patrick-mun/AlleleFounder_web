"""Vues minces de lancement et de suivi des analyses simulées."""

from __future__ import annotations

import uuid

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import redirect, render

from allelefounder.accounts.access import app_access_required
from allelefounder.accounts.models import Membership
from allelefounder.snapshots.models import StudySnapshot
from allelefounder.snapshots.selectors import snapshot_for_organization

from .forms import AnalysisFilterForm, AnalysisLaunchForm
from .models import AnalysisRun, AnalysisStep
from .selectors import analyses_for_organization, analysis_for_organization
from .services import AnalysisLaunchError, launch_analysis, request_analysis_resume

WRITE_ROLES = (Membership.Role.ADMIN, Membership.Role.ANALYST)
RUN_PRESENTATION = {
    AnalysisRun.Status.QUEUED: ("○", "En attente d’un worker disponible."),
    AnalysisRun.Status.RUNNING: ("…", "Le worker simulé traite cette analyse."),
    AnalysisRun.Status.SUCCEEDED: (
        "✓",
        "Le scénario simulé est terminé sans conclusion scientifique.",
    ),
    AnalysisRun.Status.FAILED: (
        "×",
        "Une erreur technique simulée a interrompu le run.",
    ),
    AnalysisRun.Status.BLOCKED: (
        "!",
        "Une porte contractuelle simulée empêche la poursuite.",
    ),
}
STEP_PRESENTATION = {
    AnalysisStep.Status.PENDING: "○",
    AnalysisStep.Status.RUNNING: "…",
    AnalysisStep.Status.SUCCEEDED: "✓",
    AnalysisStep.Status.FAILED: "×",
    AnalysisStep.Status.BLOCKED: "!",
    AnalysisStep.Status.NOT_EVALUATED: "—",
}


@app_access_required(roles=WRITE_ROLES)
def launch(request: HttpRequest, snapshot_id: str) -> HttpResponse:
    """Crée uniquement une intention durable ; aucun calcul ne se fait ici."""
    snapshot = _snapshot_or_404(request, snapshot_id)
    if snapshot.status != StudySnapshot.Status.APPROVED:
        raise Http404
    initial = {
        "launch_token": uuid.uuid4(),
        "simulation_scenario": AnalysisRun.SimulationScenario.SUCCESS,
    }
    form = AnalysisLaunchForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        try:
            run, created = launch_analysis(
                organization=request.organization,  # type: ignore[attr-defined]
                snapshot=snapshot,
                actor=request.user,
                launch_token=form.cleaned_data["launch_token"],
                simulation_scenario=form.cleaned_data["simulation_scenario"],
            )
        except AnalysisLaunchError as error:
            form.add_error(None, str(error))
        else:
            if created:
                messages.success(
                    request,
                    "L’analyse simulée est en attente. "
                    "Le worker la traitera séparément.",
                )
            else:
                messages.info(request, "Cette demande avait déjà été enregistrée.")
            return redirect("analyses:detail", public_id=run.public_id)
    return render(
        request,
        "analyses/launch.html",
        {**_app_context(request), "snapshot": snapshot, "form": form},
    )


@app_access_required()
def analysis_list(request: HttpRequest) -> HttpResponse:
    """Liste les runs du tenant avec des filtres validés."""
    organization = request.organization  # type: ignore[attr-defined]
    form = AnalysisFilterForm(request.GET or None)
    query = ""
    status = ""
    if form.is_valid():
        query = form.cleaned_data["query"].strip()
        status = form.cleaned_data["status"]
    runs = analyses_for_organization(organization, query=query, status=status)
    return render(
        request,
        "analyses/list.html",
        {
            **_app_context(request),
            "form": form,
            "has_any_analysis": analyses_for_organization(organization).exists(),
            "can_launch_analysis": _can_write(request),
            "analysis_rows": [
                {"run": run, "symbol": RUN_PRESENTATION[run.status][0]} for run in runs
            ],
        },
    )


@app_access_required()
def detail(request: HttpRequest, public_id: str) -> HttpResponse:
    """Présente les étapes, tentatives et diagnostics sûrs d'un run."""
    run = _analysis_or_404(request, public_id)
    symbol, explanation = RUN_PRESENTATION[run.status]
    return render(
        request,
        "analyses/detail.html",
        {
            **_app_context(request),
            "analysis_run": run,
            "run_symbol": symbol,
            "run_explanation": explanation,
            "step_rows": [
                {"step": step, "symbol": STEP_PRESENTATION[step.status]}
                for step in run.steps.all()
            ],
            "can_resume": _can_write(request) and run.can_resume,
        },
    )


@app_access_required(roles=WRITE_ROLES)
def resume(request: HttpRequest, public_id: str) -> HttpResponse:
    """Demande une reprise idempotente sans exécuter le worker dans HTTP."""
    if request.method != "POST":
        raise Http404
    run = _analysis_or_404(request, public_id)
    try:
        request_analysis_resume(
            organization=request.organization,  # type: ignore[attr-defined]
            analysis_run=run,
            actor=request.user,
        )
    except ValidationError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, "La reprise simulée a été remise en file.")
    return redirect("analyses:detail", public_id=run.public_id)


def _snapshot_or_404(request: HttpRequest, public_id: str) -> StudySnapshot:
    snapshot = snapshot_for_organization(
        request.organization,
        public_id,  # type: ignore[attr-defined]
    )
    if snapshot is None:
        raise Http404
    return snapshot


def _analysis_or_404(request: HttpRequest, public_id: str) -> AnalysisRun:
    run = analysis_for_organization(
        request.organization,
        public_id,  # type: ignore[attr-defined]
    )
    if run is None:
        raise Http404
    return run


def _app_context(request: HttpRequest) -> dict[str, object]:
    return {
        "organization": request.organization,  # type: ignore[attr-defined]
        "membership": request.membership,  # type: ignore[attr-defined]
        "developer_preview": getattr(request, "developer_preview", False),
        "developer_preview_writable": getattr(
            request, "developer_preview_writable", False
        ),
    }


def _can_write(request: HttpRequest) -> bool:
    return (
        not getattr(request, "developer_preview", False)
        or getattr(request, "developer_preview_writable", False)
    ) and request.membership.role in WRITE_ROLES  # type: ignore[attr-defined]
