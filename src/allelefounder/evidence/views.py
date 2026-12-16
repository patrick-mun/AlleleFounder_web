"""Vues minces du parcours sources et preuves de génotype."""

from typing import Any

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import redirect, render

from allelefounder.accounts.access import app_access_required
from allelefounder.accounts.models import Membership
from allelefounder.studies.models import (
    AnalyticalGroup,
    BiologicalSample,
    Study,
    TargetVariant,
)
from allelefounder.studies.selectors import (
    study_for_organization,
    study_workflow_steps,
)
from allelefounder.studies.services import StudyRevisionConflict

from .forms import (
    AssignmentConfirmationForm,
    BatchSourceUploadForm,
    GenotypeEvidenceForm,
)
from .inspection import EvidenceInspectionError
from .models import SampleSourceAssignment, SourceFile
from .selectors import (
    active_evidence_for_individual,
    active_source_for_individual,
    assignment_for_study,
    assignments_for_study,
    individual_for_evidence,
    individuals_with_evidence,
    source_link_for_study,
    sources_for_study,
)
from .services import (
    confirm_sample_source_assignment,
    deactivate_sample_source_assignment,
    deactivate_source_link,
    qualify_confirmed_source,
    save_genotype_evidence,
    upload_source_files,
)

WRITE_ROLES = (Membership.Role.ADMIN, Membership.Role.ANALYST)
CONFLICT_MESSAGE = "Le brouillon a changé. Rechargez la page avant de recommencer."


@app_access_required()
def sources(request: HttpRequest, public_id: str) -> HttpResponse:
    study = _study_or_404(request, public_id)
    return render(
        request,
        "evidence/sources.html",
        {
            **_study_context(request, study),
            "sources": sources_for_study(study),
            "assignments": assignments_for_study(study),
            "samples": BiologicalSample.objects.filter(study=study, is_active=True)
            .select_related("individual__family")
            .order_by("individual__family__family_code", "sample_id"),
            "upload_form": BatchSourceUploadForm(initial={"revision": study.revision}),
        },
    )


@app_access_required(roles=WRITE_ROLES)
def source_batch_upload(request: HttpRequest, public_id: str) -> HttpResponse:
    if request.method != "POST":
        raise Http404
    study = _study_or_404(request, public_id)
    form = BatchSourceUploadForm(request.POST, request.FILES)
    if form.is_valid():
        try:
            assignments = upload_source_files(
                organization=request.organization,  # type: ignore[attr-defined]
                study=study,
                actor=request.user,
                expected_revision=form.cleaned_data["revision"],
                uploads=form.cleaned_data["files"],
            )
        except StudyRevisionConflict:
            messages.error(request, CONFLICT_MESSAGE)
        except (ValidationError, EvidenceInspectionError) as error:
            message = getattr(error, "message", None) or "; ".join(error.messages)
            messages.error(request, message)
        else:
            messages.success(
                request,
                f"{len(assignments)} fichier(s) enregistré(s) à rapprocher.",
            )
    else:
        messages.error(request, "Sélectionnez au moins un fichier ACPA valide.")
    return redirect("evidence:sources", public_id=study.public_id)


@app_access_required(roles=WRITE_ROLES)
def assignment_confirm(
    request: HttpRequest, public_id: str, assignment_id: str
) -> HttpResponse:
    if request.method != "POST":
        raise Http404
    study = _study_or_404(request, public_id)
    assignment = assignment_for_study(study, assignment_id)
    if assignment is None:
        raise Http404
    form = AssignmentConfirmationForm(request.POST, study=study)
    if form.is_valid():
        try:
            confirm_sample_source_assignment(
                organization=request.organization,  # type: ignore[attr-defined]
                study=study,
                assignment=assignment,
                sample=form.cleaned_data["sample"],
                actor=request.user,
                expected_revision=form.cleaned_data["revision"],
            )
        except StudyRevisionConflict:
            messages.error(request, CONFLICT_MESSAGE)
        except ValidationError as error:
            messages.error(request, "; ".join(error.messages))
        else:
            messages.success(request, "L’affectation a été confirmée humainement.")
    else:
        messages.error(request, "Choisissez un échantillon actif de cette étude.")
    return redirect("evidence:sources", public_id=study.public_id)


@app_access_required(roles=WRITE_ROLES)
def assignment_deactivate(
    request: HttpRequest, public_id: str, assignment_id: str
) -> HttpResponse:
    if request.method != "POST":
        raise Http404
    study = _study_or_404(request, public_id)
    assignment = assignment_for_study(study, assignment_id)
    if assignment is None:
        raise Http404
    try:
        deactivate_sample_source_assignment(
            organization=request.organization,  # type: ignore[attr-defined]
            study=study,
            assignment=assignment,
            actor=request.user,
            expected_revision=int(request.POST.get("revision", "0")),
        )
    except (StudyRevisionConflict, ValueError):
        messages.error(request, CONFLICT_MESSAGE)
    except ValidationError as error:
        messages.error(request, "; ".join(error.messages))
    else:
        messages.success(request, "L’affectation a été désactivée et reste tracée.")
    return redirect("evidence:sources", public_id=study.public_id)


@app_access_required(roles=WRITE_ROLES)
def assignment_qualify(
    request: HttpRequest, public_id: str, assignment_id: str
) -> HttpResponse:
    if request.method != "POST":
        raise Http404
    study = _study_or_404(request, public_id)
    assignment = assignment_for_study(study, assignment_id)
    if assignment is None:
        raise Http404
    try:
        result = qualify_confirmed_source(
            organization=request.organization,  # type: ignore[attr-defined]
            study=study,
            assignment=assignment,
            actor=request.user,
            expected_revision=int(request.POST.get("revision", "0")),
        )
    except (StudyRevisionConflict, ValueError):
        messages.error(request, CONFLICT_MESSAGE)
    except ValidationError as error:
        messages.error(request, "; ".join(error.messages))
    else:
        if result.accepted:
            messages.success(request, result.message)
        else:
            messages.error(request, f"{result.message} Code : {result.code}.")
    return redirect("evidence:sources", public_id=study.public_id)


@app_access_required(roles=WRITE_ROLES)
def source_unassign(request: HttpRequest, public_id: str, link_id: str) -> HttpResponse:
    if request.method != "POST":
        raise Http404
    study = _study_or_404(request, public_id)
    link = source_link_for_study(study, link_id)
    if link is None:
        raise Http404
    try:
        deactivate_source_link(
            organization=request.organization,  # type: ignore[attr-defined]
            study=study,
            link=link,
            actor=request.user,
            expected_revision=int(request.POST.get("revision", "0")),
        )
    except (StudyRevisionConflict, ValueError):
        messages.error(request, CONFLICT_MESSAGE)
    except ValidationError as error:
        messages.error(request, "; ".join(error.messages))
    else:
        messages.success(
            request, "Le rattachement et sa preuve active ont été retirés."
        )
    return redirect("evidence:sources", public_id=study.public_id)


@app_access_required()
def genotypes(request: HttpRequest, public_id: str) -> HttpResponse:
    study = _study_or_404(request, public_id)
    return render(
        request,
        "evidence/genotypes.html",
        {
            **_study_context(request, study),
            "individuals": individuals_with_evidence(study),
        },
    )


@app_access_required()
def genotype_edit(
    request: HttpRequest, public_id: str, individual_id: str
) -> HttpResponse:
    study = _study_or_404(request, public_id)
    individual = individual_for_evidence(
        request.organization,
        study,
        individual_id,  # type: ignore[attr-defined]
    )
    if individual is None:
        raise Http404
    active = active_evidence_for_individual(individual)
    form = GenotypeEvidenceForm(
        request.POST or None,
        initial={
            "revision": study.revision,
            "genotype": active.genotype if active else "",
            "genotype_source": active.genotype_source if active else "",
            "measurement_method": active.measurement_method if active else "",
            "verification_status": active.verification_status if active else "DECLARED",
        },
    )
    status_code = 200
    if request.method == "POST":
        if not _can_write(request):
            return redirect("permission-denied")
        if form.is_valid():
            try:
                save_genotype_evidence(
                    organization=request.organization,  # type: ignore[attr-defined]
                    study=study,
                    individual=individual,
                    actor=request.user,
                    expected_revision=form.cleaned_data["revision"],
                    values={
                        key: value
                        for key, value in form.cleaned_data.items()
                        if key != "revision"
                    },
                )
            except StudyRevisionConflict:
                form.add_error(None, CONFLICT_MESSAGE)
                status_code = 409
            except ValidationError as error:
                _add_validation_error(form, error)
            else:
                messages.success(
                    request, "La preuve cible versionnée a été enregistrée."
                )
                return redirect("evidence:genotypes", public_id=study.public_id)
    return render(
        request,
        "evidence/genotype_form.html",
        {
            **_study_context(request, study),
            "individual": individual,
            "source_link": active_source_for_individual(individual),
            "active_evidence": active,
            "form": form,
        },
        status=status_code,
    )


def _study_or_404(request: HttpRequest, public_id: str) -> Study:
    study = study_for_organization(
        request.organization,
        public_id,  # type: ignore[attr-defined]
    )
    if study is None:
        raise Http404
    return study


def _study_context(request: HttpRequest, study: Study) -> dict[str, Any]:
    return {
        "organization": request.organization,  # type: ignore[attr-defined]
        "membership": request.membership,  # type: ignore[attr-defined]
        "developer_preview": getattr(request, "developer_preview", False),
        "developer_preview_writable": getattr(
            request, "developer_preview_writable", False
        ),
        "can_write_studies": _can_write(request),
        "study": study,
        "study_steps": study_workflow_steps(
            study,
            current_route_name=(
                request.resolver_match.view_name if request.resolver_match else ""
            ),
        ),
        "has_target": TargetVariant.objects.filter(study=study).exists(),
        "family_count": study.families.count(),
        "individual_count": study.individuals.count(),
        "approved_group_count": study.analytical_groups.filter(
            status=AnalyticalGroup.Status.APPROVED
        ).count(),
        "source_count": study.source_files.filter(
            status__in=(SourceFile.Status.REFERENCED, SourceFile.Status.VALIDATED)
        ).count(),
        "assigned_source_count": study.sample_source_assignments.filter(
            is_active=True,
            status=SampleSourceAssignment.Status.CONFIRMED,
        ).count(),
        "genotype_count": study.genotype_evidence.filter(is_active=True).count(),
    }


def _can_write(request: HttpRequest) -> bool:
    preview_allows_writes = getattr(request, "developer_preview_writable", False)
    return (
        not getattr(request, "developer_preview", False) or preview_allows_writes
    ) and request.membership.role in WRITE_ROLES  # type: ignore[attr-defined]


def _add_validation_error(form: Any, error: ValidationError) -> None:
    if hasattr(error, "error_dict"):
        for field, errors in error.error_dict.items():
            target = field if field in form.fields else None
            for item in errors:
                form.add_error(target, item)
        return
    for item in error.error_list:
        form.add_error(None, item)
