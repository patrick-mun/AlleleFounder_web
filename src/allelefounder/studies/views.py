"""Vues minces de consultation et d'édition des études."""

from typing import Any

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.http import Http404, HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from allelefounder.accounts.access import app_access_required
from allelefounder.accounts.forms import PersonalOpenAICredentialForm
from allelefounder.accounts.models import Membership, PersonalOpenAICredential
from allelefounder.evidence.inspection import EvidenceInspectionError
from allelefounder.evidence.models import SourceFile
from allelefounder.evidence.selectors import active_source_for_individual
from allelefounder.evidence.services import save_individual_with_upload

from .analysis_preparation import (
    ANALYSIS_PREPARATION_OPTIONS,
    RequirementLevel,
    optional_files_for_analyses,
    required_files_for_analyses,
    section_requirements_by_level,
    selected_analysis_options,
)
from .clinical_research import (
    apply_clinical_revision,
    dismiss_clinical_revision,
    queue_clinical_research_task,
    queue_clinical_revision,
)
from .forms import (
    AnalyticalGroupActionForm,
    AnalyticalGroupForm,
    BibliographyReferenceActionForm,
    ClinicalRevisionActionForm,
    ClinicalRevisionRequestForm,
    ControlImportForm,
    FamilyDeleteForm,
    FamilyForm,
    IndividualForm,
    StudyAnalysisPreparationForm,
    StudyClinicalContextForm,
    StudyContextForm,
    TargetVariantForm,
)
from .models import (
    AnalyticalGroup,
    ClinicalResearchTask,
    ClinicalRevisionProposal,
    Family,
    Individual,
    SampleExternalIdentifier,
    Study,
    StudyAnalysisPreparation,
    StudyBibliographyReference,
    StudyClinicalContext,
    TargetVariant,
)
from .selectors import (
    analytical_group_for_study,
    analytical_groups_for_study,
    family_for_study,
    individual_for_family,
    studies_for_organization,
    study_for_organization,
    study_workflow_steps,
)
from .services import (
    StudyRevisionConflict,
    approve_analytical_group,
    create_analytical_group,
    create_analytical_group_version,
    create_family,
    create_study,
    delete_empty_family,
    import_control_samples,
    save_analysis_preparation,
    save_study_clinical_context,
    save_target_variant,
    set_bibliography_reference_dismissed,
    update_analytical_group_draft,
    update_study_context,
)

WRITE_ROLES = (Membership.Role.ADMIN, Membership.Role.ANALYST)
CONFLICT_MESSAGE = (
    "Ce brouillon a été modifié dans une autre session. Rechargez la page avant "
    "de recommencer."
)
ANALYSIS_PREPARATION_NEXT_ROUTES = frozenset(
    {
        "studies:context",
        "studies:target",
        "studies:families",
        "studies:groups",
        "evidence:sources",
        "evidence:genotypes",
        "snapshots:review",
        "snapshots:freeze",
    }
)


@app_access_required()
def study_list(request: HttpRequest) -> HttpResponse:
    """Liste et filtre les études de l'organisation active."""
    return render(request, "studies/study_list.html", _study_list_context(request))


@app_access_required(roles=WRITE_ROLES)
def study_create(request: HttpRequest) -> HttpResponse:
    """Ouvre le dialogue de création ou crée l'étude."""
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
            return redirect("studies:context", public_id=study.public_id)
    return render(
        request,
        "studies/study_list.html",
        _study_list_context(
            request,
            creation_form=form,
            show_creation_dialog=True,
        ),
    )


@app_access_required()
def study_detail(request: HttpRequest, public_id: str) -> HttpResponse:
    """Présente la synthèse opérationnelle du brouillon."""
    study = _study_or_404(request, public_id)
    context = _study_context(request, study)
    context.update(_synthesis_preparation_context(request, study))
    context.update(_clinical_research_context(study))
    return render(request, "studies/study_detail.html", context)


@app_access_required()
def study_context(request: HttpRequest, public_id: str) -> HttpResponse:
    """Affiche ou modifie l'étape de contexte."""
    study = _study_or_404(request, public_id)
    preparation = StudyAnalysisPreparation.objects.filter(study=study).first()
    clinical_context = StudyClinicalContext.objects.filter(study=study).first()
    openai_credential = PersonalOpenAICredential.objects.filter(
        user=request.user
    ).first()
    form_kind = request.POST.get("form_kind")
    is_preparation_submission = form_kind == "preparation"
    is_clinical_submission = form_kind == "clinical"
    form = StudyContextForm(
        request.POST
        if request.method == "POST"
        and not is_preparation_submission
        and not is_clinical_submission
        else None,
        instance=study,
        initial={"revision": study.revision},
    )
    preparation_form = StudyAnalysisPreparationForm(
        request.POST if is_preparation_submission else None,
        instance=preparation,
        initial={"revision": study.revision},
    )
    clinical_form = StudyClinicalContextForm(
        request.POST if is_clinical_submission else None,
        study=study,
        instance=clinical_context,
        initial={"revision": study.revision},
    )
    status_code = 200
    if request.method == "POST":
        if not _can_write(request):
            return redirect("permission-denied")
        active_form = (
            preparation_form
            if is_preparation_submission
            else clinical_form
            if is_clinical_submission
            else form
        )
        if active_form.is_valid() and is_preparation_submission:
            try:
                save_analysis_preparation(
                    organization=request.organization,  # type: ignore[attr-defined]
                    study=study,
                    actor=request.user,
                    expected_revision=preparation_form.cleaned_data["revision"],
                    values=_cleaned_values(preparation_form),
                )
            except StudyRevisionConflict:
                preparation_form.add_error(None, CONFLICT_MESSAGE)
                status_code = 409
            except ValidationError as error:
                _add_validation_error(preparation_form, error)
            else:
                messages.success(
                    request, "La préparation des analyses a été enregistrée."
                )
                next_route = request.POST.get("preparation_next_route", "")
                if next_route not in ANALYSIS_PREPARATION_NEXT_ROUTES:
                    next_route = "studies:context"
                return redirect(next_route, public_id=study.public_id)
        elif active_form.is_valid() and is_clinical_submission:
            clinical_action = request.POST.get("clinical_action", "save")
            try:
                save_study_clinical_context(
                    organization=request.organization,  # type: ignore[attr-defined]
                    study=study,
                    actor=request.user,
                    expected_revision=clinical_form.cleaned_data["revision"],
                    values=_cleaned_values(
                        clinical_form,
                        exclude={"selected_references"},
                    ),
                    selected_reference_ids=(
                        reference.pk
                        for reference in clinical_form.cleaned_data[
                            "selected_references"
                        ]
                    ),
                    validate=clinical_action == "validate",
                )
            except StudyRevisionConflict:
                clinical_form.add_error(None, CONFLICT_MESSAGE)
                status_code = 409
            except ValidationError as error:
                _add_validation_error(clinical_form, error)
            else:
                if clinical_action in {"search", "generate"}:
                    action = (
                        ClinicalResearchTask.Action.SEARCH_SOURCES
                        if clinical_action == "search"
                        else ClinicalResearchTask.Action.GENERATE_DRAFT
                    )
                    try:
                        queue_clinical_research_task(
                            organization=request.organization,  # type: ignore[attr-defined]
                            study=study,
                            actor=request.user,
                            action=action,
                        )
                    except ValidationError as error:
                        messages.error(request, error.messages[0])
                    else:
                        message = (
                            "La recherche Europe PMC et PubMed a été planifiée."
                            if clinical_action == "search"
                            else "La génération du brouillon sourcé a été planifiée."
                        )
                        messages.success(request, message)
                    return redirect("studies:context", public_id=study.public_id)
                message = (
                    "La description clinique a été validée."
                    if clinical_action == "validate"
                    else "Le contexte clinique a été enregistré."
                )
                messages.success(request, message)
                return redirect("studies:context", public_id=study.public_id)
        elif active_form.is_valid():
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
        {
            **_study_context(request, study),
            "form": form,
            "preparation_form": preparation_form,
            "clinical_form": clinical_form,
            "clinical_context": clinical_context,
            **_clinical_bibliography_context(request, study, clinical_form),
            **_clinical_research_context(study),
            **_analysis_preparation_context(preparation_form),
            **_openai_credential_context(openai_credential),
        },
        status=status_code,
    )


@app_access_required()
@require_GET
def clinical_research_task_status(request: HttpRequest, public_id: str) -> JsonResponse:
    """Indique si une tâche documentaire de l’étude reste active."""
    study = _study_or_404(request, public_id)
    has_active_tasks = ClinicalResearchTask.objects.filter(
        organization=request.organization,  # type: ignore[attr-defined]
        study=study,
        status__in=(
            ClinicalResearchTask.Status.READY,
            ClinicalResearchTask.Status.LEASED,
        ),
    ).exists()
    response = JsonResponse({"has_active_tasks": has_active_tasks})
    response.headers["Cache-Control"] = "no-store"
    return response


@app_access_required(roles=WRITE_ROLES)
@require_POST
def bibliography_reference_dismiss(
    request: HttpRequest,
    public_id: str,
    reference_id: str,
) -> HttpResponse:
    """Écarte une référence tout en conservant sa trace de vérification."""
    return _set_bibliography_reference_visibility(
        request,
        public_id=public_id,
        reference_id=reference_id,
        dismissed=True,
    )


@app_access_required(roles=WRITE_ROLES)
@require_POST
def bibliography_reference_restore(
    request: HttpRequest,
    public_id: str,
    reference_id: str,
) -> HttpResponse:
    """Restaure une référence précédemment écartée."""
    return _set_bibliography_reference_visibility(
        request,
        public_id=public_id,
        reference_id=reference_id,
        dismissed=False,
    )


def _assistant_json_requested(request: HttpRequest) -> bool:
    """Distingue l'amélioration progressive du parcours HTML historique."""
    return "application/json" in request.headers.get("Accept", "")


def _assistant_error_response(message: str, *, status: int) -> JsonResponse:
    """Expose un diagnostic sûr et directement affichable dans le panneau."""
    return JsonResponse({"message": message}, status=status)


def _clinical_revision_proposal_or_404(
    request: HttpRequest,
    study: Study,
    proposal_id: str,
) -> ClinicalRevisionProposal:
    """Résout une proposition dans les frontières étude–organisation."""
    proposals = ClinicalRevisionProposal.objects.filter(
        public_id=proposal_id,
        organization=request.organization,  # type: ignore[attr-defined]
        study=study,
    )
    if not _can_write(request):
        proposals = proposals.filter(
            requested_by=request.user,
            request_kind=ClinicalRevisionProposal.RequestKind.EXPLANATION,
        )
    proposal = proposals.prefetch_related("tasks").first()
    if proposal is None:
        raise Http404
    return proposal


def _clinical_revision_context(
    request: HttpRequest,
    *,
    study: Study,
    proposal: ClinicalRevisionProposal | None,
    assistant_notice: str = "",
) -> dict[str, Any]:
    """Construit un état réutilisable par la page et ses réponses asynchrones."""
    task = proposal.tasks.first() if proposal is not None else None
    is_active = task is not None and task.status in (
        ClinicalResearchTask.Status.READY,
        ClinicalResearchTask.Status.LEASED,
    )
    request_initial: dict[str, object] = {"revision": study.revision}
    if proposal is not None:
        request_initial.update(
            {
                "source_excerpt": proposal.source_excerpt,
                "selection_start": proposal.selection_start,
                "selection_end": proposal.selection_end,
                "request_kind": proposal.request_kind,
                "instruction": proposal.instruction,
            }
        )
    can_write = _can_write(request)
    revision_form = ClinicalRevisionRequestForm(
        initial=request_initial,
        can_revise=can_write,
    )
    if is_active:
        for field in revision_form.fields.values():
            field.disabled = True
    return {
        "study": study,
        "can_write": can_write,
        "openai_credential_verified": PersonalOpenAICredential.objects.filter(
            user=request.user,
            status=PersonalOpenAICredential.Status.VERIFIED,
        ).exists(),
        "clinical_revision_form": revision_form,
        "clinical_revision_action_form": ClinicalRevisionActionForm(
            initial={"revision": study.revision},
            auto_id=False,
        ),
        "clinical_revision_proposal": proposal,
        "clinical_revision_task": task,
        "clinical_revision_task_is_active": is_active,
        "assistant_notice": assistant_notice,
    }


def _render_clinical_revision_content(
    request: HttpRequest,
    *,
    context: dict[str, Any],
) -> str:
    """Rend le fil du panneau depuis le même gabarit que la page complète."""
    return render_to_string(
        "studies/includes/clinical_revision_content.html",
        context,
        request=request,
    )


@app_access_required()
def clinical_report_preview(request: HttpRequest, public_id: str) -> HttpResponse:
    """Prévisualise le texte clinique et son annexe bibliographique."""
    study = _study_or_404(request, public_id)
    clinical_context = StudyClinicalContext.objects.filter(study=study).first()
    references = list(
        StudyBibliographyReference.objects.filter(
            organization=request.organization,  # type: ignore[attr-defined]
            study=study,
            clinical_context=clinical_context,
            is_in_current_corpus=True,
            is_selected=True,
            is_dismissed=False,
            verification_status=(
                StudyBibliographyReference.VerificationStatus.VERIFIED
            ),
            access_status=StudyBibliographyReference.AccessStatus.OPEN,
            publication_status__in=(
                StudyBibliographyReference.PublicationStatus.CURRENT,
                StudyBibliographyReference.PublicationStatus.CORRECTED,
            ),
        )
    )
    if clinical_context is not None and clinical_context.synthesis_citation_order:
        citation_rank = {
            pmcid: rank
            for rank, pmcid in enumerate(clinical_context.synthesis_citation_order)
        }
        references.sort(
            key=lambda reference: citation_rank.get(
                reference.pmcid,
                len(citation_rank),
            )
        )
    revision_proposals = ClinicalRevisionProposal.objects.filter(
        organization=request.organization,  # type: ignore[attr-defined]
        study=study,
        clinical_context=clinical_context,
    )
    if not _can_write(request):
        revision_proposals = revision_proposals.filter(
            requested_by=request.user,
            request_kind=ClinicalRevisionProposal.RequestKind.EXPLANATION,
        )
    latest_revision_proposal = (
        revision_proposals.prefetch_related("tasks").first()
        if clinical_context is not None
        else None
    )
    return render(
        request,
        "studies/clinical_report_preview.html",
        {
            **_study_context(request, study),
            "clinical_context": clinical_context,
            "bibliography_references": references,
            **_clinical_revision_context(
                request,
                study=study,
                proposal=latest_revision_proposal,
            ),
        },
    )


@app_access_required()
@require_GET
def clinical_revision_status(
    request: HttpRequest,
    public_id: str,
    proposal_id: str,
) -> JsonResponse:
    """Retourne l'état d'une demande précise sans recharger le rapport."""
    study = _study_or_404(request, public_id)
    proposal = _clinical_revision_proposal_or_404(request, study, proposal_id)
    context = _clinical_revision_context(request, study=study, proposal=proposal)
    response = JsonResponse(
        {
            "state": proposal.status,
            "is_active": context["clinical_revision_task_is_active"],
            "content_html": _render_clinical_revision_content(
                request,
                context=context,
            ),
        },
        status=202 if context["clinical_revision_task_is_active"] else 200,
    )
    response.headers["Cache-Control"] = "no-store"
    return response


@app_access_required()
@require_POST
def clinical_revision_request(request: HttpRequest, public_id: str) -> HttpResponse:
    """Planifie une explication ou révision à partir d'une sélection exacte."""
    study = _study_or_404(request, public_id)
    can_write = _can_write(request)
    if (
        request.POST.get("request_kind")
        == ClinicalRevisionProposal.RequestKind.REVISION
        and not can_write
    ):
        if _assistant_json_requested(request):
            return _assistant_error_response(
                "Votre rôle permet d'expliquer un passage, mais pas de le réviser.",
                status=403,
            )
        return redirect("permission-denied")
    form = ClinicalRevisionRequestForm(request.POST, can_revise=can_write)
    if not form.is_valid():
        if _assistant_json_requested(request):
            return _assistant_error_response(
                "La demande à l'assistant est incomplète.",
                status=400,
            )
        messages.error(request, "La demande à l'assistant est incomplète.")
        return redirect("studies:clinical-report-preview", public_id=study.public_id)
    try:
        proposal = queue_clinical_revision(
            organization=request.organization,  # type: ignore[attr-defined]
            study=study,
            actor=request.user,
            expected_revision=form.cleaned_data["revision"],
            source_excerpt=form.cleaned_data["source_excerpt"],
            selection_start=form.cleaned_data["selection_start"],
            selection_end=form.cleaned_data["selection_end"],
            request_kind=form.cleaned_data["request_kind"],
            instruction=form.cleaned_data["instruction"],
        )
    except StudyRevisionConflict:
        if _assistant_json_requested(request):
            return _assistant_error_response(CONFLICT_MESSAGE, status=409)
        messages.error(request, CONFLICT_MESSAGE)
    except ValidationError as error:
        if _assistant_json_requested(request):
            return _assistant_error_response(error.messages[0], status=409)
        messages.error(request, error.messages[0])
    else:
        if _assistant_json_requested(request):
            context = _clinical_revision_context(
                request,
                study=study,
                proposal=proposal,
            )
            return JsonResponse(
                {
                    "state": proposal.status,
                    "status_url": reverse(
                        "studies:clinical-revision-status",
                        args=(study.public_id, proposal.public_id),
                    ),
                    "content_html": _render_clinical_revision_content(
                        request,
                        context=context,
                    ),
                },
                status=202,
            )
        if (
            form.cleaned_data["request_kind"]
            == ClinicalRevisionProposal.RequestKind.EXPLANATION
        ):
            messages.success(request, "L'explication est en préparation.")
        else:
            messages.success(
                request,
                "La proposition de correction est en préparation.",
            )
    return redirect("studies:clinical-report-preview", public_id=study.public_id)


@app_access_required(roles=WRITE_ROLES)
@require_POST
def clinical_revision_apply(
    request: HttpRequest,
    public_id: str,
    proposal_id: str,
) -> HttpResponse:
    """Applique une proposition après confirmation humaine explicite."""
    study = _study_or_404(request, public_id)
    form = ClinicalRevisionActionForm(request.POST)
    if not form.is_valid():
        if _assistant_json_requested(request):
            return _assistant_error_response(
                "La révision de l’étude est invalide.",
                status=400,
            )
        messages.error(request, "La révision de l’étude est invalide.")
        return redirect("studies:clinical-report-preview", public_id=study.public_id)
    try:
        clinical_context = apply_clinical_revision(
            organization=request.organization,  # type: ignore[attr-defined]
            study=study,
            actor=request.user,
            expected_revision=form.cleaned_data["revision"],
            proposal_public_id=proposal_id,
        )
    except StudyRevisionConflict:
        if _assistant_json_requested(request):
            return _assistant_error_response(CONFLICT_MESSAGE, status=409)
        messages.error(request, CONFLICT_MESSAGE)
    except ValidationError as error:
        if _assistant_json_requested(request):
            return _assistant_error_response(error.messages[0], status=409)
        messages.error(request, error.messages[0])
    else:
        if _assistant_json_requested(request):
            study.refresh_from_db(fields=("revision",))
            context = _clinical_revision_context(
                request,
                study=study,
                proposal=None,
                assistant_notice="La correction a été appliquée au brouillon.",
            )
            return JsonResponse(
                {
                    "state": ClinicalRevisionProposal.Status.APPLIED,
                    "study_revision": study.revision,
                    "clinical_description": clinical_context.clinical_description,
                    "content_html": _render_clinical_revision_content(
                        request,
                        context=context,
                    ),
                }
            )
        messages.success(request, "La correction a été appliquée au brouillon.")
    return redirect("studies:clinical-report-preview", public_id=study.public_id)


@app_access_required(roles=WRITE_ROLES)
@require_POST
def clinical_revision_dismiss(
    request: HttpRequest,
    public_id: str,
    proposal_id: str,
) -> HttpResponse:
    """Écarte une proposition sans modifier le brouillon."""
    study = _study_or_404(request, public_id)
    form = ClinicalRevisionActionForm(request.POST)
    if not form.is_valid():
        if _assistant_json_requested(request):
            return _assistant_error_response(
                "La révision de l’étude est invalide.",
                status=400,
            )
        messages.error(request, "La révision de l’étude est invalide.")
        return redirect("studies:clinical-report-preview", public_id=study.public_id)
    try:
        dismissed_proposal = dismiss_clinical_revision(
            organization=request.organization,  # type: ignore[attr-defined]
            study=study,
            actor=request.user,
            proposal_public_id=proposal_id,
        )
    except ValidationError as error:
        if _assistant_json_requested(request):
            return _assistant_error_response(error.messages[0], status=409)
        messages.error(request, error.messages[0])
    else:
        if _assistant_json_requested(request):
            notice = (
                "L'explication a été fermée."
                if dismissed_proposal.request_kind
                == ClinicalRevisionProposal.RequestKind.EXPLANATION
                else "La proposition a été écartée."
            )
            context = _clinical_revision_context(
                request,
                study=study,
                proposal=None,
                assistant_notice=notice,
            )
            return JsonResponse(
                {
                    "state": ClinicalRevisionProposal.Status.DISMISSED,
                    "study_revision": study.revision,
                    "content_html": _render_clinical_revision_content(
                        request,
                        context=context,
                    ),
                }
            )
        if (
            dismissed_proposal.request_kind
            == ClinicalRevisionProposal.RequestKind.EXPLANATION
        ):
            messages.success(request, "L'explication a été fermée.")
        else:
            messages.success(request, "La proposition a été écartée.")
    return redirect("studies:clinical-report-preview", public_id=study.public_id)


@app_access_required()
def analysis_preparation_preview(request: HttpRequest, public_id: str) -> HttpResponse:
    """Prévisualise le document déclaratif sans enregistrer ni exécuter."""
    study = _study_or_404(request, public_id)
    preparation = StudyAnalysisPreparation.objects.filter(study=study).first()
    form = StudyAnalysisPreparationForm(
        request.POST or None,
        instance=preparation,
        initial={"revision": study.revision},
    )
    if request.method == "POST" and not _can_write(request):
        return redirect("permission-denied")
    if request.method == "POST" and not form.is_valid():
        return render(
            request,
            "studies/study_context.html",
            {
                **_study_context(request, study),
                "form": StudyContextForm(
                    instance=study, initial={"revision": study.revision}
                ),
                "preparation_form": form,
                "clinical_form": StudyClinicalContextForm(
                    study=study,
                    instance=StudyClinicalContext.objects.filter(study=study).first(),
                    initial={"revision": study.revision},
                ),
                "clinical_context": StudyClinicalContext.objects.filter(
                    study=study
                ).first(),
                **_clinical_bibliography_context(
                    request,
                    study,
                    StudyClinicalContextForm(
                        study=study,
                        instance=StudyClinicalContext.objects.filter(
                            study=study
                        ).first(),
                        initial={"revision": study.revision},
                    ),
                ),
                **_analysis_preparation_context(form),
            },
            status=400,
        )
    values = (
        form.cleaned_data
        if request.method == "POST"
        else {
            "inheritance_mode": (
                preparation.inheritance_mode
                if preparation
                else StudyAnalysisPreparation.InheritanceMode.UNKNOWN
            ),
            "variant_effect": (
                preparation.variant_effect
                if preparation
                else StudyAnalysisPreparation.VariantEffect.UNKNOWN
            ),
            "penetrance": (
                preparation.penetrance
                if preparation
                else StudyAnalysisPreparation.Penetrance.UNKNOWN
            ),
            "selected_analyses": (preparation.selected_analyses if preparation else []),
        }
    )
    selected_keys = values["selected_analyses"]
    context = _study_context(request, study)
    context.update(
        {
            "inheritance_mode_label": _choice_label(
                StudyAnalysisPreparation.InheritanceMode.choices,
                values["inheritance_mode"],
            ),
            "variant_effect_label": _choice_label(
                StudyAnalysisPreparation.VariantEffect.choices,
                values["variant_effect"],
            ),
            "penetrance_label": _choice_label(
                StudyAnalysisPreparation.Penetrance.choices,
                values["penetrance"],
            ),
            "selected_analysis_options": selected_analysis_options(selected_keys),
            **_preparation_requirements_context(selected_keys),
        }
    )
    return render(request, "studies/analysis_preparation_preview.html", context)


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


@app_access_required()
def groups(request: HttpRequest, public_id: str) -> HttpResponse:
    """Présente le registre versionné des groupes analytiques."""
    study = _study_or_404(request, public_id)
    group_form = AnalyticalGroupForm(
        instance=AnalyticalGroup(
            organization=request.organization,  # type: ignore[attr-defined]
            study=study,
            created_by=request.user,
        ),
        study=study,
        initial={"revision": study.revision},
    )
    return render(
        request,
        "studies/groups.html",
        {
            **_study_context(request, study),
            "groups": analytical_groups_for_study(study),
            "group_form": group_form,
        },
    )


@app_access_required(roles=WRITE_ROLES)
def group_create(request: HttpRequest, public_id: str) -> HttpResponse:
    """Crée un groupe analytique en brouillon."""
    if request.method != "POST":
        raise Http404
    study = _study_or_404(request, public_id)
    form = AnalyticalGroupForm(
        request.POST,
        instance=AnalyticalGroup(
            organization=request.organization,  # type: ignore[attr-defined]
            study=study,
            created_by=request.user,
        ),
        study=study,
    )
    if form.is_valid():
        try:
            group = create_analytical_group(
                organization=request.organization,  # type: ignore[attr-defined]
                study=study,
                actor=request.user,
                expected_revision=form.cleaned_data["revision"],
                values=_cleaned_values(form, exclude={"samples"}),
                samples=form.cleaned_data["samples"],
            )
        except StudyRevisionConflict:
            form.add_error(None, CONFLICT_MESSAGE)
        except ValidationError as error:
            _add_validation_error(form, error)
        else:
            messages.success(request, "Le groupe analytique est en préparation.")
            return redirect(
                "studies:group-detail",
                public_id=study.public_id,
                group_id=group.public_id,
            )
    return render(
        request,
        "studies/groups.html",
        {
            **_study_context(request, study),
            "groups": analytical_groups_for_study(study),
            "group_form": form,
        },
        status=409 if form.non_field_errors() else 200,
    )


@app_access_required()
def group_detail(request: HttpRequest, public_id: str, group_id: str) -> HttpResponse:
    """Affiche une version et ses appartenances sans résolution inter-tenant."""
    study = _study_or_404(request, public_id)
    group = analytical_group_for_study(study, group_id)
    if group is None:
        raise Http404
    return _group_detail_response(request, study, group)


@app_access_required(roles=WRITE_ROLES)
def group_update(request: HttpRequest, public_id: str, group_id: str) -> HttpResponse:
    """Met à jour les métadonnées et membres d'un brouillon."""
    if request.method != "POST":
        raise Http404
    study = _study_or_404(request, public_id)
    group = analytical_group_for_study(study, group_id)
    if group is None:
        raise Http404
    form = AnalyticalGroupForm(request.POST, instance=group, study=study)
    if form.is_valid():
        try:
            update_analytical_group_draft(
                organization=request.organization,  # type: ignore[attr-defined]
                study=study,
                group=group,
                actor=request.user,
                expected_revision=form.cleaned_data["revision"],
                values=_cleaned_values(form, exclude={"samples"}),
                samples=form.cleaned_data["samples"],
            )
        except StudyRevisionConflict:
            form.add_error(None, CONFLICT_MESSAGE)
        except ValidationError as error:
            _add_validation_error(form, error)
        else:
            messages.success(request, "Le brouillon du groupe a été enregistré.")
            return redirect(
                "studies:group-detail",
                public_id=study.public_id,
                group_id=group.public_id,
            )
    return _group_detail_response(request, study, group, group_form=form)


@app_access_required(roles=WRITE_ROLES)
def group_approve(request: HttpRequest, public_id: str, group_id: str) -> HttpResponse:
    """Approuve une version après confirmation humaine."""
    if request.method != "POST":
        raise Http404
    study = _study_or_404(request, public_id)
    group = analytical_group_for_study(study, group_id)
    if group is None:
        raise Http404
    form = AnalyticalGroupActionForm(request.POST)
    if form.is_valid():
        try:
            approve_analytical_group(
                organization=request.organization,  # type: ignore[attr-defined]
                study=study,
                group=group,
                actor=request.user,
                expected_revision=form.cleaned_data["revision"],
            )
        except (StudyRevisionConflict, ValidationError) as error:
            messages.error(request, str(error))
        else:
            messages.success(request, "La version du groupe a été approuvée.")
    return redirect(
        "studies:group-detail",
        public_id=study.public_id,
        group_id=group.public_id,
    )


@app_access_required(roles=WRITE_ROLES)
def group_new_version(
    request: HttpRequest, public_id: str, group_id: str
) -> HttpResponse:
    """Crée un brouillon successeur sans modifier la version approuvée."""
    if request.method != "POST":
        raise Http404
    study = _study_or_404(request, public_id)
    group = analytical_group_for_study(study, group_id)
    if group is None:
        raise Http404
    form = AnalyticalGroupActionForm(request.POST)
    if form.is_valid():
        try:
            new_group = create_analytical_group_version(
                organization=request.organization,  # type: ignore[attr-defined]
                study=study,
                group=group,
                actor=request.user,
                expected_revision=form.cleaned_data["revision"],
            )
        except (StudyRevisionConflict, ValidationError) as error:
            messages.error(request, str(error))
        else:
            messages.success(request, "Une nouvelle version est en préparation.")
            return redirect(
                "studies:group-detail",
                public_id=study.public_id,
                group_id=new_group.public_id,
            )
    return redirect(
        "studies:group-detail",
        public_id=study.public_id,
        group_id=group.public_id,
    )


@app_access_required(roles=WRITE_ROLES)
def group_import_controls(
    request: HttpRequest, public_id: str, group_id: str
) -> HttpResponse:
    """Importe un registre borné dans un groupe témoin en brouillon."""
    if request.method != "POST":
        raise Http404
    study = _study_or_404(request, public_id)
    group = analytical_group_for_study(study, group_id)
    if group is None:
        raise Http404
    form = ControlImportForm(request.POST, request.FILES)
    if form.is_valid():
        try:
            imported = import_control_samples(
                organization=request.organization,  # type: ignore[attr-defined]
                study=study,
                group=group,
                actor=request.user,
                expected_revision=form.cleaned_data["revision"],
                rows=form.parsed_rows,
            )
        except StudyRevisionConflict:
            form.add_error(None, CONFLICT_MESSAGE)
        except ValidationError as error:
            _add_validation_error(form, error)
        else:
            messages.success(
                request,
                f"{len(imported)} témoin(s) synthétique(s) ont été importés.",
            )
            return redirect(
                "studies:group-detail",
                public_id=study.public_id,
                group_id=group.public_id,
            )
    return _group_detail_response(request, study, group, import_form=form)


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
                message += (
                    " La source ACPA a été enregistrée et doit encore être "
                    "confirmée dans la table de rapprochement."
                )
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


def _group_detail_response(
    request: HttpRequest,
    study: Study,
    group: AnalyticalGroup,
    *,
    group_form: AnalyticalGroupForm | None = None,
    import_form: ControlImportForm | None = None,
) -> HttpResponse:
    """Construit la page d'une version avec des formulaires tenantés."""
    if group_form is None:
        group_form = AnalyticalGroupForm(
            instance=group,
            study=study,
            initial={"revision": study.revision},
        )
    if import_form is None:
        import_form = ControlImportForm(initial={"revision": study.revision})
    return render(
        request,
        "studies/group_detail.html",
        {
            **_study_context(request, study),
            "group": group,
            "group_form": group_form,
            "import_form": import_form,
        },
        status=409 if group_form.non_field_errors() else 200,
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


def _study_list_context(
    request: HttpRequest,
    *,
    creation_form: StudyContextForm | None = None,
    show_creation_dialog: bool = False,
) -> dict[str, Any]:
    """Construit la liste et son dialogue de création tenanté."""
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
            "creation_form": creation_form,
            "show_creation_dialog": show_creation_dialog,
        }
    )
    return context


def _study_context(request: HttpRequest, study: Study) -> dict[str, Any]:
    context = _app_context(request)
    context.update(
        {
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
            "control_group_count": study.analytical_groups.filter(
                status=AnalyticalGroup.Status.APPROVED,
                role=AnalyticalGroup.Role.INDEPENDENT_CONTROL,
            ).count(),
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


def _analysis_preparation_context(
    form: StudyAnalysisPreparationForm,
) -> dict[str, Any]:
    selected_keys = (
        form.data.getlist("selected_analyses")
        if form.is_bound
        else list(form.initial.get("selected_analyses", []))
    )
    if not form.is_bound and form.instance.pk:
        selected_keys = form.instance.selected_analyses
    return {
        "analysis_cards": tuple(
            zip(
                ANALYSIS_PREPARATION_OPTIONS,
                form["selected_analyses"],
                strict=True,
            )
        ),
        "selected_analysis_options": selected_analysis_options(selected_keys),
        **_preparation_requirements_context(selected_keys),
    }


def _preparation_requirements_context(
    selected_keys: list[str] | tuple[str, ...],
) -> dict[str, Any]:
    """Prépare la restitution du contrat d’entrées calculé."""
    return {
        "required_sections": section_requirements_by_level(
            selected_keys,
            RequirementLevel.REQUIRED,
        ),
        "optional_sections": section_requirements_by_level(
            selected_keys,
            RequirementLevel.OPTIONAL,
        ),
        "not_required_sections": section_requirements_by_level(
            selected_keys,
            RequirementLevel.NOT_REQUIRED,
        ),
        "required_files": required_files_for_analyses(selected_keys),
        "optional_files": optional_files_for_analyses(selected_keys),
    }


def _clinical_bibliography_context(
    request: HttpRequest,
    study: Study,
    form: StudyClinicalContextForm,
) -> dict[str, Any]:
    selected_filter = request.GET.get("bibliography_filter", "all")
    all_references = StudyBibliographyReference.objects.filter(
        organization=request.organization,  # type: ignore[attr-defined]
        study=study,
        is_in_current_corpus=True,
    )
    references = all_references.filter(is_dismissed=False)
    if selected_filter == "selected":
        visible_references = references.filter(is_selected=True)
    elif selected_filter == "review":
        visible_references = references.exclude(
            verification_status=(
                StudyBibliographyReference.VerificationStatus.VERIFIED
            ),
            access_status=StudyBibliographyReference.AccessStatus.OPEN,
        )
    elif selected_filter == "dismissed":
        visible_references = all_references.filter(is_dismissed=True)
    else:
        selected_filter = "all"
        visible_references = references
    checkbox_by_reference_id = {
        str(checkbox.data["value"]): checkbox
        for checkbox in form["selected_references"]
    }
    visible_reference_rows = tuple(
        (reference, checkbox_by_reference_id.get(str(reference.pk)))
        for reference in visible_references
    )
    selected_references = references.filter(is_selected=True)
    return {
        "bibliography_filter": selected_filter,
        "bibliography_reference_rows": visible_reference_rows,
        "bibliography_total": references.count(),
        "bibliography_visible_count": min(5, visible_references.count()),
        "bibliography_result_count": visible_references.count(),
        "bibliography_dismissed_count": all_references.filter(
            is_dismissed=True
        ).count(),
        "bibliography_verified_count": references.filter(
            verification_status=(
                StudyBibliographyReference.VerificationStatus.VERIFIED
            ),
            access_status=StudyBibliographyReference.AccessStatus.OPEN,
        ).count(),
        "bibliography_selected_count": selected_references.count(),
        "bibliography_selected_verified_count": references.filter(
            is_selected=True,
            verification_status=(
                StudyBibliographyReference.VerificationStatus.VERIFIED
            ),
            access_status=StudyBibliographyReference.AccessStatus.OPEN,
            publication_status__in=(
                StudyBibliographyReference.PublicationStatus.CURRENT,
                StudyBibliographyReference.PublicationStatus.CORRECTED,
            ),
        ).count(),
    }


def _synthesis_preparation_context(
    request: HttpRequest,
    study: Study,
) -> dict[str, Any]:
    """Expose la préparation documentaire sur la synthèse de l'étude."""
    clinical_context = StudyClinicalContext.objects.filter(
        organization=request.organization,  # type: ignore[attr-defined]
        study=study,
    ).first()
    if clinical_context is None:
        return {
            "clinical_context": None,
            "synthesis_selected_count": 0,
            "synthesis_full_text_count": 0,
            "synthesis_abstract_only_count": 0,
            "synthesis_evidence_count": 0,
            "synthesis_outline": (),
            "synthesis_comparative_tables": (),
        }

    selected_references = StudyBibliographyReference.objects.filter(
        organization=request.organization,  # type: ignore[attr-defined]
        study=study,
        clinical_context=clinical_context,
        is_in_current_corpus=True,
        is_selected=True,
        is_dismissed=False,
    )
    return {
        "clinical_context": clinical_context,
        "synthesis_selected_count": selected_references.count(),
        "synthesis_full_text_count": selected_references.filter(
            full_text_status=StudyBibliographyReference.FullTextStatus.AVAILABLE,
        ).count(),
        "synthesis_abstract_only_count": selected_references.filter(
            full_text_status=StudyBibliographyReference.FullTextStatus.ABSTRACT_ONLY,
        ).count(),
        "synthesis_evidence_count": selected_references.exclude(
            evidence_card={}
        ).count(),
        "synthesis_outline": clinical_context.synthesis_outline,
        "synthesis_comparative_tables": (clinical_context.synthesis_comparative_tables),
    }


def _set_bibliography_reference_visibility(
    request: HttpRequest,
    *,
    public_id: str,
    reference_id: str,
    dismissed: bool,
) -> HttpResponse:
    study = _study_or_404(request, public_id)
    form = BibliographyReferenceActionForm(request.POST)
    if form.is_valid():
        try:
            set_bibliography_reference_dismissed(
                organization=request.organization,  # type: ignore[attr-defined]
                study=study,
                actor=request.user,
                reference_public_id=reference_id,
                expected_revision=form.cleaned_data["revision"],
                dismissed=dismissed,
            )
        except StudyRevisionConflict:
            messages.error(request, CONFLICT_MESSAGE)
        except ValidationError as error:
            messages.error(request, error.messages[0])
        else:
            message = (
                "La référence a été retirée de la bibliographie."
                if dismissed
                else "La référence a été restaurée dans la bibliographie."
            )
            messages.success(request, message)
    destination = reverse("studies:context", args=(study.public_id,))
    selected_filter = "dismissed" if not dismissed else "all"
    return redirect(
        f"{destination}?bibliography_filter={selected_filter}#bibliography-title"
    )


def _clinical_research_context(study: Study) -> dict[str, Any]:
    tasks = ClinicalResearchTask.objects.filter(study=study).order_by(
        "action", "-queued_at"
    )
    latest_by_action: dict[str, ClinicalResearchTask] = {}
    for task in tasks:
        latest_by_action.setdefault(task.action, task)
    active_statuses = {
        ClinicalResearchTask.Status.READY,
        ClinicalResearchTask.Status.LEASED,
    }
    return {
        "bibliography_search_task": latest_by_action.get(
            ClinicalResearchTask.Action.SEARCH_SOURCES
        ),
        "clinical_draft_task": latest_by_action.get(
            ClinicalResearchTask.Action.GENERATE_DRAFT
        ),
        "clinical_research_has_active_task": any(
            task.status in active_statuses for task in latest_by_action.values()
        ),
    }


def _openai_credential_context(
    credential: PersonalOpenAICredential | None,
) -> dict[str, Any]:
    return {
        "openai_credential": credential,
        "openai_credential_form": PersonalOpenAICredentialForm(
            has_saved_key=credential is not None,
            initial={"project_id": credential.project_id if credential else ""},
        ),
    }


def _choice_label(choices: Any, value: str) -> str:
    return dict(choices).get(value, value)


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
