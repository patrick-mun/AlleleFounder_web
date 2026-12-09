"""Vues minces de consultation et d'édition des études."""

from typing import Any

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import redirect, render

from allelefounder.accounts.access import app_access_required
from allelefounder.accounts.models import Membership
from allelefounder.evidence.inspection import EvidenceInspectionError
from allelefounder.evidence.models import SourceFile
from allelefounder.evidence.selectors import active_source_for_individual
from allelefounder.evidence.services import save_individual_with_upload

from .forms import (
    FamilyDeleteForm,
    FamilyForm,
    IndividualForm,
    StudyContextForm,
    TargetVariantForm,
)
from .models import (
    Family,
    Individual,
    SampleExternalIdentifier,
    Study,
    TargetVariant,
)
from .selectors import (
    family_for_study,
    individual_for_family,
    studies_for_organization,
    study_for_organization,
)
from .services import (
    StudyRevisionConflict,
    create_family,
    create_study,
    delete_empty_family,
    save_target_variant,
    update_study_context,
)

WRITE_ROLES = (Membership.Role.ADMIN, Membership.Role.ANALYST)
CONFLICT_MESSAGE = (
    "Ce brouillon a été modifié dans une autre session. Rechargez la page avant "
    "de recommencer."
)


@app_access_required()
def study_list(request: HttpRequest) -> HttpResponse:
    """Liste et filtre les études de l'organisation active."""
    search = request.GET.get("q", "").strip()
    status = request.GET.get("status", "").strip()
    context = _app_context(request)
    context.update(
        {
            "studies": studies_for_organization(
                request.organization,
                search=search,
                status=status,  # type: ignore[attr-defined]
            ),
            "search": search,
            "selected_status": status,
            "status_choices": Study.Status.choices,
        }
    )
    return render(request, "studies/study_list.html", context)


@app_access_required(roles=WRITE_ROLES)
def study_create(request: HttpRequest) -> HttpResponse:
    """Crée le contexte initial d'une étude."""
    form = StudyContextForm(request.POST or None, creating=True)
    if request.method == "POST" and form.is_valid():
        values = _cleaned_values(form)
        try:
            study = create_study(
                organization=request.organization,  # type: ignore[attr-defined]
                actor=request.user,
                values=values,
            )
        except ValidationError as error:
            _add_validation_error(form, error)
        else:
            messages.success(request, "Le brouillon d’étude a été créé.")
            return redirect("studies:target", public_id=study.public_id)
    return render(
        request,
        "studies/study_context.html",
        {**_app_context(request), "form": form, "study": None},
    )


@app_access_required()
def study_detail(request: HttpRequest, public_id: str) -> HttpResponse:
    """Présente le résumé et l'historique du brouillon."""
    study = _study_or_404(request, public_id)
    context = _study_context(request, study)
    context["revision_events"] = study.revision_events.select_related("actor")[:12]
    return render(request, "studies/study_detail.html", context)


@app_access_required()
def study_context(request: HttpRequest, public_id: str) -> HttpResponse:
    """Affiche ou modifie l'étape de contexte."""
    study = _study_or_404(request, public_id)
    form = StudyContextForm(
        request.POST or None,
        instance=study,
        initial={"revision": study.revision},
    )
    status_code = 200
    if request.method == "POST":
        if not _can_write(request):
            return redirect("permission-denied")
        if form.is_valid():
            try:
                updated = update_study_context(
                    organization=request.organization,  # type: ignore[attr-defined]
                    study=study,
                    actor=request.user,
                    expected_revision=form.cleaned_data["revision"],
                    values=_cleaned_values(form),
                )
            except StudyRevisionConflict:
                form.add_error(None, CONFLICT_MESSAGE)
                status_code = 409
            except ValidationError as error:
                _add_validation_error(form, error)
            else:
                messages.success(request, "Le contexte de l’étude a été enregistré.")
                return redirect("studies:target", public_id=updated.public_id)
    return render(
        request,
        "studies/study_context.html",
        {**_study_context(request, study), "form": form},
        status=status_code,
    )


@app_access_required()
def target_variant(request: HttpRequest, public_id: str) -> HttpResponse:
    """Affiche ou enregistre la définition moléculaire de la cible."""
    study = _study_or_404(request, public_id)
    target = TargetVariant.objects.filter(study=study).first()
    instance = target or TargetVariant(study=study, assembly=study.assembly)
    form = TargetVariantForm(
        request.POST or None,
        instance=instance,
        initial={"revision": study.revision},
    )
    status_code = 200
    if request.method == "POST":
        if not _can_write(request):
            return redirect("permission-denied")
        if form.is_valid():
            try:
                save_target_variant(
                    organization=request.organization,  # type: ignore[attr-defined]
                    study=study,
                    actor=request.user,
                    expected_revision=form.cleaned_data["revision"],
                    values=_cleaned_values(form),
                )
            except StudyRevisionConflict:
                form.add_error(None, CONFLICT_MESSAGE)
                status_code = 409
            except ValidationError as error:
                _add_validation_error(form, error)
            else:
                messages.success(request, "La variante cible a été enregistrée.")
                return redirect("studies:families", public_id=study.public_id)
    return render(
        request,
        "studies/target_variant.html",
        {**_study_context(request, study), "form": form, "target": target},
        status=status_code,
    )


@app_access_required()
def families(request: HttpRequest, public_id: str) -> HttpResponse:
    """Présente les familles et leurs individus."""
    study = _study_or_404(request, public_id)
    family_form = FamilyForm(
        instance=Family(study=study), initial={"revision": study.revision}
    )
    return render(
        request,
        "studies/families.html",
        {**_study_context(request, study), "family_form": family_form},
    )


@app_access_required(roles=WRITE_ROLES)
def family_create(request: HttpRequest, public_id: str) -> HttpResponse:
    """Ajoute une famille depuis l'étape familles."""
    if request.method != "POST":
        raise Http404
    study = _study_or_404(request, public_id)
    form = FamilyForm(request.POST, instance=Family(study=study))
    if form.is_valid():
        try:
            create_family(
                organization=request.organization,  # type: ignore[attr-defined]
                study=study,
                actor=request.user,
                expected_revision=form.cleaned_data["revision"],
                values=_cleaned_values(form),
            )
        except StudyRevisionConflict:
            form.add_error(None, CONFLICT_MESSAGE)
        except ValidationError as error:
            _add_validation_error(form, error)
        else:
            messages.success(request, "La famille a été ajoutée.")
            return redirect("studies:families", public_id=study.public_id)
    return render(
        request,
        "studies/families.html",
        {**_study_context(request, study), "family_form": form},
        status=409 if form.non_field_errors() else 200,
    )


@app_access_required(roles=WRITE_ROLES)
def family_delete(request: HttpRequest, public_id: str, family_id: str) -> HttpResponse:
    """Confirme puis supprime une famille vide du brouillon."""
    study = _study_or_404(request, public_id)
    family = family_for_study(study, family_id)
    if family is None:
        raise Http404
    form = FamilyDeleteForm(
        request.POST or None,
        initial={"revision": study.revision},
    )
    status_code = 200
    if request.method == "POST" and form.is_valid():
        try:
            delete_empty_family(
                organization=request.organization,  # type: ignore[attr-defined]
                study=study,
                family=family,
                actor=request.user,
                expected_revision=form.cleaned_data["revision"],
            )
        except StudyRevisionConflict:
            form.add_error(None, CONFLICT_MESSAGE)
            status_code = 409
        except ValidationError as error:
            _add_validation_error(form, error)
            status_code = 409
        else:
            messages.success(request, "La famille vide a été supprimée.")
            return redirect("studies:families", public_id=study.public_id)
    return render(
        request,
        "studies/family_confirm_delete.html",
        {
            **_study_context(request, study),
            "family": family,
            "delete_form": form,
            "has_individuals": family.individuals.exists(),
        },
        status=status_code,
    )


@app_access_required(roles=WRITE_ROLES)
def individual_create(
    request: HttpRequest, public_id: str, family_id: str
) -> HttpResponse:
    """Ajoute un individu à une famille tenantée."""
    study = _study_or_404(request, public_id)
    family = family_for_study(study, family_id)
    if family is None:
        raise Http404
    instance = Individual(study=study, family=family)
    form = IndividualForm(
        request.POST or None,
        request.FILES or None,
        instance=instance,
        family=family,
        initial={"revision": study.revision},
    )
    return _individual_form_response(
        request,
        study,
        family,
        form,
        individual=None,
    )


@app_access_required(roles=WRITE_ROLES)
def individual_edit(
    request: HttpRequest, public_id: str, family_id: str, individual_id: str
) -> HttpResponse:
    """Modifie les métadonnées et relations d'un individu."""
    study = _study_or_404(request, public_id)
    family = family_for_study(study, family_id)
    if family is None:
        raise Http404
    individual = individual_for_family(family, individual_id)
    if individual is None:
        raise Http404
    active_link = active_source_for_individual(individual)
    form = IndividualForm(
        request.POST or None,
        request.FILES or None,
        instance=individual,
        family=family,
        has_active_source=active_link is not None,
        initial={"revision": study.revision},
    )
    return _individual_form_response(
        request,
        study,
        family,
        form,
        individual=individual,
    )


def _individual_form_response(
    request: HttpRequest,
    study: Study,
    family: Family,
    form: IndividualForm,
    *,
    individual: Individual | None,
) -> HttpResponse:
    status_code = 200
    if request.method == "POST" and form.is_valid():
        try:
            save_individual_with_upload(
                organization=request.organization,  # type: ignore[attr-defined]
                study=study,
                family=family,
                individual=individual,
                actor=request.user,
                expected_revision=form.cleaned_data["revision"],
                values=_cleaned_values(
                    form,
                    exclude={
                        "source_file",
                        "external_identifier_type",
                        "external_identifier_issuer",
                        "external_identifier_value",
                    },
                ),
                source_upload=form.cleaned_data.get("source_file"),
                external_identifier_values=form.external_identifier_values(),
            )
            source_was_uploaded = form.cleaned_data.get("source_file") is not None
            message = (
                "L’individu et son échantillon ont été mis à jour."
                if individual is not None
                else "L’individu et son échantillon ont été ajoutés."
            )
            if source_was_uploaded:
                message += " La source ACPA facultative a aussi été enregistrée."
        except EvidenceInspectionError as error:
            form.add_error("source_file", error.message)
        except StudyRevisionConflict:
            form.add_error(None, CONFLICT_MESSAGE)
            status_code = 409
        except ValidationError as error:
            _add_validation_error(form, error)
        else:
            messages.success(request, message)
            return redirect("studies:families", public_id=study.public_id)
    return render(
        request,
        "studies/individual_form.html",
        {
            **_study_context(request, study),
            "family": family,
            "form": form,
            "active_source": active_source_for_individual(individual)
            if individual is not None
            else None,
            "external_identifiers": SampleExternalIdentifier.objects.filter(
                sample__individual=individual,
                sample__is_primary=True,
                sample__is_active=True,
                is_active=True,
            )
            if individual is not None
            else (),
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


def _app_context(request: HttpRequest) -> dict[str, Any]:
    return {
        "organization": request.organization,  # type: ignore[attr-defined]
        "membership": request.membership,  # type: ignore[attr-defined]
        "developer_preview": getattr(request, "developer_preview", False),
        "developer_preview_writable": getattr(
            request, "developer_preview_writable", False
        ),
        "can_write_studies": _can_write(request),
    }


def _study_context(request: HttpRequest, study: Study) -> dict[str, Any]:
    context = _app_context(request)
    context.update(
        {
            "study": study,
            "has_target": TargetVariant.objects.filter(study=study).exists(),
            "family_count": study.families.count(),
            "individual_count": study.individuals.count(),
            "source_count": study.source_files.filter(
                status__in=(SourceFile.Status.REFERENCED, SourceFile.Status.VALIDATED)
            ).count(),
            "assigned_source_count": study.individual_sources.filter(
                is_active=True
            ).count(),
            "genotype_count": study.genotype_evidence.filter(is_active=True).count(),
        }
    )
    return context


def _can_write(request: HttpRequest) -> bool:
    preview_allows_writes = getattr(request, "developer_preview_writable", False)
    return (
        not getattr(request, "developer_preview", False) or preview_allows_writes
    ) and request.membership.role in WRITE_ROLES  # type: ignore[attr-defined]


def _cleaned_values(form: Any, *, exclude: set[str] | None = None) -> dict[str, Any]:
    excluded = {"revision", *(exclude or set())}
    return {
        key: value for key, value in form.cleaned_data.items() if key not in excluded
    }


def _add_validation_error(form: Any, error: ValidationError) -> None:
    if hasattr(error, "error_dict"):
        for field, errors in error.error_dict.items():
            target = field if field in form.fields else None
            for item in errors:
                form.add_error(target, item)
        return
    for item in error.error_list:
        form.add_error(None, item)
