"""Vues de vérification et de gel, sans exécution scientifique."""

from __future__ import annotations

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse

from allelefounder.accounts.access import app_access_required
from allelefounder.accounts.models import Membership
from allelefounder.studies.models import Study
from allelefounder.studies.selectors import (
    study_for_organization,
    study_workflow_steps,
)

from .compiler import CompilationDiagnostic, compile_study_inputs
from .selectors import (
    snapshot_for_organization,
    snapshots_for_organization,
    snapshots_for_study,
)
from .services import (
    SnapshotIntegrityError,
    SnapshotOutdated,
    approve_snapshot,
    prepare_snapshot_candidate,
    read_snapshot_artifact,
)

DOWNLOADABLE_FILES = frozenset(
    {"samples.tsv", "variant.yaml", "genotypes.tsv", "pipeline.yaml"}
)
WRITE_ROLES = (Membership.Role.ADMIN, Membership.Role.ANALYST)


@app_access_required()
def review(request: HttpRequest, public_id: str) -> HttpResponse:
    """Affiche les diagnostics et l'aperçu canonique de la révision courante."""
    study = _study_or_404(request, public_id)
    result = compile_study_inputs(study)
    previews = [
        {"name": name, "content": content.decode("utf-8")}
        for name, content in result.files.items()
    ]
    return render(
        request,
        "snapshots/review.html",
        {
            **_app_context(request),
            "study": study,
            "study_steps": study_workflow_steps(
                study,
                current_route_name=(
                    request.resolver_match.view_name if request.resolver_match else ""
                ),
            ),
            "result": result,
            "diagnostics": [
                {
                    "code": diagnostic.code,
                    "message": diagnostic.message,
                    "correction_url": _correction_url(study, diagnostic),
                }
                for diagnostic in result.diagnostics
            ],
            "previews": previews,
            "can_write_snapshots": _can_write(request),
        },
    )


@app_access_required()
def download_preview(
    request: HttpRequest, public_id: str, file_name: str
) -> HttpResponse:
    """Diffuse un fichier recompilé après contrôle tenant côté serveur."""
    if file_name not in DOWNLOADABLE_FILES:
        raise Http404
    study = _study_or_404(request, public_id)
    result = compile_study_inputs(study)
    if not result.is_ready:
        raise Http404
    response = HttpResponse(
        result.files[file_name], content_type="text/plain; charset=utf-8"
    )
    response["Content-Disposition"] = f'attachment; filename="{file_name}"'
    response["X-Content-Type-Options"] = "nosniff"
    return response


@app_access_required()
def freeze(request: HttpRequest, public_id: str) -> HttpResponse:
    """Présente les candidats et instantanés d'une étude."""
    study = _study_or_404(request, public_id)
    compilation = compile_study_inputs(study)
    snapshots = list(snapshots_for_study(study))
    return render(
        request,
        "snapshots/freeze.html",
        {
            **_app_context(request),
            "study": study,
            "study_steps": study_workflow_steps(
                study,
                current_route_name=(
                    request.resolver_match.view_name if request.resolver_match else ""
                ),
            ),
            "result": compilation,
            "snapshots": snapshots,
            "can_write_snapshots": _can_write(request),
        },
    )


@app_access_required(roles=WRITE_ROLES)
def prepare(request: HttpRequest, public_id: str) -> HttpResponse:
    """Prépare un candidat à partir de l'empreinte explicitement revue."""
    if request.method != "POST":
        raise Http404
    study = _study_or_404(request, public_id)
    try:
        snapshot = prepare_snapshot_candidate(
            organization=request.organization,  # type: ignore[attr-defined]
            study=study,
            actor=request.user,
            expected_revision=_posted_revision(request),
            reviewed_digest=request.POST.get("review_digest", ""),
        )
    except (ValidationError, SnapshotOutdated, SnapshotIntegrityError) as error:
        messages.error(request, str(error))
        return redirect("snapshots:review", public_id=study.public_id)
    messages.success(
        request,
        "Le candidat a été stocké. Vérifiez son manifest avant de l’approuver.",
    )
    return redirect("snapshots:detail", snapshot_id=snapshot.public_id)


@app_access_required()
def snapshot_list(request: HttpRequest) -> HttpResponse:
    """Liste les instantanés de l'organisation active."""
    return render(
        request,
        "snapshots/snapshot_list.html",
        {
            **_app_context(request),
            "snapshots": snapshots_for_organization(
                request.organization  # type: ignore[attr-defined]
            ),
        },
    )


@app_access_required()
def detail(request: HttpRequest, snapshot_id: str) -> HttpResponse:
    """Affiche le manifest et les provenances d'un instantané tenanté."""
    snapshot = _snapshot_or_404(request, snapshot_id)
    current = compile_study_inputs(snapshot.study)
    return render(
        request,
        "snapshots/detail.html",
        {
            **_app_context(request),
            "snapshot": snapshot,
            "study": snapshot.study,
            "candidate_is_current": (
                snapshot.study.revision == snapshot.study_revision
                and current.is_ready
                and current.review_digest == snapshot.review_digest
            ),
            "can_write_snapshots": _can_write(request),
        },
    )


@app_access_required(roles=WRITE_ROLES)
def approve(request: HttpRequest, snapshot_id: str) -> HttpResponse:
    """Approuve un candidat si l'étude et le stockage sont inchangés."""
    if request.method != "POST":
        raise Http404
    snapshot = _snapshot_or_404(request, snapshot_id)
    try:
        approved = approve_snapshot(
            organization=request.organization,  # type: ignore[attr-defined]
            snapshot=snapshot,
            actor=request.user,
            expected_revision=_posted_revision(request),
            reviewed_digest=request.POST.get("review_digest", ""),
        )
    except (ValidationError, SnapshotOutdated, SnapshotIntegrityError) as error:
        messages.error(request, str(error))
    else:
        messages.success(request, "L’instantané est approuvé et désormais immuable.")
        snapshot = approved
    return redirect("snapshots:detail", snapshot_id=snapshot.public_id)


@app_access_required()
def download_artifact(
    request: HttpRequest, snapshot_id: str, file_name: str
) -> HttpResponse:
    """Diffuse un artefact stocké après contrôle tenant et intégrité."""
    snapshot = _snapshot_or_404(request, snapshot_id)
    artifact = snapshot.artifacts.filter(name=file_name).first()
    if artifact is None:
        raise Http404
    try:
        content = read_snapshot_artifact(artifact)
    except SnapshotIntegrityError:
        raise Http404 from None
    response = HttpResponse(content, content_type=artifact.content_type)
    response["Content-Disposition"] = f'attachment; filename="{artifact.name}"'
    response["X-Content-Type-Options"] = "nosniff"
    return response


def _study_or_404(request: HttpRequest, public_id: str) -> Study:
    study = study_for_organization(
        request.organization,
        public_id,  # type: ignore[attr-defined]
    )
    if study is None:
        raise Http404
    return study


def _snapshot_or_404(request: HttpRequest, public_id: str):
    snapshot = snapshot_for_organization(
        request.organization,  # type: ignore[attr-defined]
        public_id,
    )
    if snapshot is None:
        raise Http404
    return snapshot


def _correction_url(study: Study, diagnostic: CompilationDiagnostic) -> str:
    routes = {
        "target": "studies:target",
        "families": "studies:families",
        "sources": "evidence:sources",
        "genotypes": "evidence:genotypes",
    }
    return reverse(routes[diagnostic.step], args=(study.public_id,))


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
    preview_allows_writes = getattr(request, "developer_preview_writable", False)
    return (
        not getattr(request, "developer_preview", False) or preview_allows_writes
    ) and request.membership.role in WRITE_ROLES  # type: ignore[attr-defined]


def _posted_revision(request: HttpRequest) -> int:
    try:
        return int(request.POST.get("revision", ""))
    except ValueError as error:
        raise ValidationError("La révision transmise est invalide.") from error
