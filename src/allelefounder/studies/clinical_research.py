"""File documentaire pour la bibliographie et les brouillons cliniques."""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass
from datetime import timedelta

from cryptography.fernet import InvalidToken
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from allelefounder.accounts.ai_credentials import decrypt_api_key
from allelefounder.accounts.models import (
    AuditEvent,
    Organization,
    PersonalOpenAICredential,
    User,
)

from .bibliography_publications import (
    SOURCE_EUROPE_PMC,
    OpenAccessPublication,
)
from .bibliography_search import (
    BibliographySearchError,
    search_bibliography_sources,
)
from .models import (
    ClinicalResearchTask,
    ClinicalRevisionProposal,
    Study,
    StudyBibliographyReference,
    StudyClinicalContext,
)
from .openai_clinical import OpenAIClinicalError
from .pmc_full_text import PMCFullTextError, fetch_pmc_full_text
from .scientific_synthesis import (
    ArticleDocument,
    ClinicalAssistanceScopeError,
    EvidenceCard,
    comparative_tables,
    evidence_card_from_dict,
    extract_evidence_card,
    generate_clinical_explanation,
    generate_clinical_revision,
    generate_scientific_synthesis,
)
from .services import advance_study_revision, lock_study_revision


@dataclass(frozen=True)
class ClaimedClinicalResearchTask:
    """Jeton opaque remis uniquement au processus documentaire."""

    task_id: int
    lease_token: uuid.UUID


def queue_clinical_research_task(
    *,
    organization: Organization,
    study: Study,
    actor: User,
    action: str,
) -> ClinicalResearchTask:
    """Enregistre une intention idempotente sans exécuter d'appel distant."""
    if action not in ClinicalResearchTask.Action.values or action in (
        ClinicalResearchTask.Action.EXPLAIN_EXCERPT,
        ClinicalResearchTask.Action.REVISE_EXCERPT,
    ):
        raise ValidationError("Cette action documentaire est inconnue.")

    with transaction.atomic():
        locked_study = (
            Study.objects.select_for_update()
            .filter(pk=study.pk, organization=organization)
            .first()
        )
        if locked_study is None:
            raise ValidationError("Cette étude n’est pas accessible.")
        clinical_context = (
            StudyClinicalContext.objects.select_for_update()
            .filter(study=locked_study, organization=organization)
            .first()
        )
        if clinical_context is None:
            raise ValidationError("Enregistrez d’abord le contexte clinique.")

        input_sha256 = clinical_research_input_digest(
            clinical_context=clinical_context,
            action=action,
        )
        if action == ClinicalResearchTask.Action.GENERATE_DRAFT:
            _validate_generation_prerequisites(
                actor=actor,
                clinical_context=clinical_context,
            )

        active = (
            ClinicalResearchTask.objects.select_for_update()
            .filter(
                study=locked_study,
                action=action,
                status__in=(
                    ClinicalResearchTask.Status.READY,
                    ClinicalResearchTask.Status.LEASED,
                ),
            )
            .first()
        )
        if active is not None:
            if active.input_sha256 == input_sha256:
                return active
            raise ValidationError(
                "Une tâche documentaire est déjà en cours pour cette action."
            )

        try:
            task = ClinicalResearchTask.objects.create(
                organization=organization,
                study=locked_study,
                clinical_context=clinical_context,
                requested_by=actor,
                action=action,
                input_sha256=input_sha256,
                available_at=timezone.now(),
            )
        except IntegrityError as error:
            raise ValidationError(
                "Une tâche documentaire est déjà en cours pour cette action."
            ) from error
        AuditEvent.objects.create(
            organization=organization,
            actor=actor,
            action="study.clinical_research_queued",
            target_type="clinical_research_task",
            target_id=str(task.public_id),
        )
        return task


def queue_clinical_revision(
    *,
    organization: Organization,
    study: Study,
    actor: User,
    expected_revision: int,
    source_excerpt: str,
    selection_start: int,
    selection_end: int,
    request_kind: str,
    instruction: str,
) -> ClinicalRevisionProposal:
    """Planifie une explication ou révision sans appel distant dans la requête."""
    with transaction.atomic():
        locked_study = lock_study_revision(
            organization=organization,
            study=study,
            expected_revision=expected_revision,
        )
        clinical_context = (
            StudyClinicalContext.objects.select_for_update()
            .filter(study=locked_study, organization=organization)
            .first()
        )
        if clinical_context is None:
            raise ValidationError("Enregistrez d’abord le contexte clinique.")
        credential = PersonalOpenAICredential.objects.filter(user=actor).first()
        if (
            credential is None
            or credential.status != PersonalOpenAICredential.Status.VERIFIED
        ):
            raise ValidationError(
                "Configurez et vérifiez votre connexion OpenAI avant cette demande."
            )
        description = clinical_context.clinical_description
        if (
            selection_start < 0
            or selection_end <= selection_start
            or description[selection_start:selection_end] != source_excerpt
        ):
            raise ValidationError(
                "Le passage sélectionné ne correspond plus au texte enregistré."
            )
        if request_kind not in ClinicalRevisionProposal.RequestKind.values:
            raise ValidationError("Le type d'assistance demandé est invalide.")
        task_action = (
            ClinicalResearchTask.Action.EXPLAIN_EXCERPT
            if request_kind == ClinicalRevisionProposal.RequestKind.EXPLANATION
            else ClinicalResearchTask.Action.REVISE_EXCERPT
        )
        active = ClinicalResearchTask.objects.select_for_update().filter(
            study=locked_study,
            action__in=(
                ClinicalResearchTask.Action.EXPLAIN_EXCERPT,
                ClinicalResearchTask.Action.REVISE_EXCERPT,
            ),
            status__in=(
                ClinicalResearchTask.Status.READY,
                ClinicalResearchTask.Status.LEASED,
            ),
        )
        if active.exists():
            raise ValidationError("Une demande à l'assistant est déjà en cours.")
        proposal = ClinicalRevisionProposal(
            organization=organization,
            study=locked_study,
            clinical_context=clinical_context,
            requested_by=actor,
            source_description_sha256=_description_digest(description),
            source_excerpt=source_excerpt,
            selection_start=selection_start,
            selection_end=selection_end,
            request_kind=request_kind,
            instruction=instruction,
        )
        proposal.full_clean()
        proposal.save()
        task = ClinicalResearchTask(
            organization=organization,
            study=locked_study,
            clinical_context=clinical_context,
            revision_proposal=proposal,
            requested_by=actor,
            action=task_action,
            input_sha256=clinical_research_input_digest(
                clinical_context=clinical_context,
                action=task_action,
                revision_proposal=proposal,
            ),
            available_at=timezone.now(),
        )
        task.full_clean()
        task.save()
        AuditEvent.objects.create(
            organization=organization,
            actor=actor,
            action="study.clinical_revision_queued",
            target_type="clinical_revision_proposal",
            target_id=str(proposal.public_id),
        )
        return proposal


def clinical_research_input_digest(
    *,
    clinical_context: StudyClinicalContext,
    action: str,
    revision_proposal: ClinicalRevisionProposal | None = None,
) -> str:
    """Empreinte les seules données publiques autorisées pour chaque action."""
    payload: dict[str, object] = {
        "syndrome_name": clinical_context.syndrome_name,
        "gene_symbol": clinical_context.gene_symbol,
        "phenotype_terms": clinical_context.phenotype_terms,
    }
    if action == ClinicalResearchTask.Action.GENERATE_DRAFT:
        payload["sources"] = [
            {
                "pmcid": reference.pmcid,
                "title": reference.title,
                "abstract": reference.abstract,
            }
            for reference in _generation_references(clinical_context)
        ]
    elif action in (
        ClinicalResearchTask.Action.EXPLAIN_EXCERPT,
        ClinicalResearchTask.Action.REVISE_EXCERPT,
    ):
        if revision_proposal is None:
            raise ValidationError("La proposition de révision est absente.")
        payload = {
            "source_description_sha256": (revision_proposal.source_description_sha256),
            "source_excerpt": revision_proposal.source_excerpt,
            "selection_start": revision_proposal.selection_start,
            "selection_end": revision_proposal.selection_end,
            "request_kind": revision_proposal.request_kind,
            "instruction": revision_proposal.instruction,
        }
    encoded = json.dumps(
        payload,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _description_digest(description: str) -> str:
    return hashlib.sha256(description.encode("utf-8")).hexdigest()


@transaction.atomic
def claim_next_clinical_research_task() -> ClaimedClinicalResearchTask | None:
    """Réserve brièvement une tâche prête ou dont le bail a expiré."""
    now = timezone.now()
    ClinicalResearchTask.objects.filter(
        status=ClinicalResearchTask.Status.LEASED,
        lease_expires_at__lt=now,
    ).update(
        status=ClinicalResearchTask.Status.READY,
        lease_token=None,
        lease_expires_at=None,
        available_at=now,
        error_code="",
        safe_diagnostic="",
    )
    task = (
        ClinicalResearchTask.objects.select_for_update(skip_locked=True)
        .filter(
            status=ClinicalResearchTask.Status.READY,
            available_at__lte=now,
        )
        .order_by("available_at", "queued_at")
        .first()
    )
    if task is None:
        return None
    lease_token = uuid.uuid4()
    task.status = ClinicalResearchTask.Status.LEASED
    task.lease_token = lease_token
    task.lease_expires_at = now + timedelta(
        seconds=settings.CLINICAL_RESEARCH_TASK_LEASE_SECONDS
    )
    task.delivery_count += 1
    task.started_at = task.started_at or now
    task.save(
        update_fields=(
            "status",
            "lease_token",
            "lease_expires_at",
            "delivery_count",
            "started_at",
            "updated_at",
        )
    )
    return ClaimedClinicalResearchTask(task_id=task.pk, lease_token=lease_token)


def execute_claimed_clinical_research_task(
    claim: ClaimedClinicalResearchTask,
) -> None:
    """Exécute hors requête HTTP, puis applique le résultat sous verrou."""
    task = (
        ClinicalResearchTask.objects.select_related(
            "organization",
            "study",
            "clinical_context",
            "revision_proposal",
            "requested_by",
        )
        .filter(
            pk=claim.task_id,
            status=ClinicalResearchTask.Status.LEASED,
            lease_token=claim.lease_token,
        )
        .first()
    )
    if task is None:
        return
    if not _input_is_current(task):
        _finish_task(claim, status=ClinicalResearchTask.Status.STALE)
        return

    try:
        if task.action == ClinicalResearchTask.Action.SEARCH_SOURCES:
            result = search_bibliography_sources(
                syndrome_name=task.clinical_context.syndrome_name,
                gene_symbol=task.clinical_context.gene_symbol,
            )
            _apply_publications(
                claim,
                result.publications,
                safe_diagnostic=result.safe_diagnostic,
            )
            return
        if task.action in (
            ClinicalResearchTask.Action.EXPLAIN_EXCERPT,
            ClinicalResearchTask.Action.REVISE_EXCERPT,
        ):
            _execute_clinical_assistance(claim, task)
            return
        _execute_draft_generation(claim, task)
    except BibliographySearchError as error:
        _finish_task(
            claim,
            status=ClinicalResearchTask.Status.FAILED,
            error_code="BIBLIOGRAPHY_UNAVAILABLE",
            safe_diagnostic=str(error),
        )
    except ClinicalAssistanceScopeError as error:
        _finish_task(
            claim,
            status=ClinicalResearchTask.Status.FAILED,
            error_code="ASSISTANCE_OUT_OF_SCOPE",
            safe_diagnostic=str(error),
        )
    except (OpenAIClinicalError, InvalidToken) as error:
        diagnostic = (
            str(error)
            if isinstance(error, OpenAIClinicalError)
            else "La clé OpenAI enregistrée ne peut pas être déchiffrée."
        )
        _finish_task(
            claim,
            status=ClinicalResearchTask.Status.FAILED,
            error_code="OPENAI_UNAVAILABLE",
            safe_diagnostic=diagnostic,
        )


def _validate_generation_prerequisites(
    *, actor: User, clinical_context: StudyClinicalContext
) -> None:
    credential = PersonalOpenAICredential.objects.filter(user=actor).first()
    if (
        credential is None
        or credential.status != PersonalOpenAICredential.Status.VERIFIED
    ):
        raise ValidationError(
            "Configurez et vérifiez votre connexion OpenAI avant la génération."
        )
    if not _generation_references(clinical_context):
        raise ValidationError(
            "Sélectionnez au moins une source ouverte et vérifiée avant la génération."
        )


def _generation_references(
    clinical_context: StudyClinicalContext,
) -> tuple[StudyBibliographyReference, ...]:
    return tuple(
        StudyBibliographyReference.objects.filter(
            organization=clinical_context.organization,
            study=clinical_context.study,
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
        ).order_by("pmcid")
    )


def _input_is_current(task: ClinicalResearchTask) -> bool:
    current = StudyClinicalContext.objects.filter(
        pk=task.clinical_context_id,
        organization=task.organization,
        study=task.study,
    ).first()
    return current is not None and task.input_sha256 == clinical_research_input_digest(
        clinical_context=current,
        action=task.action,
        revision_proposal=task.revision_proposal,
    )


def _execute_clinical_assistance(
    claim: ClaimedClinicalResearchTask, task: ClinicalResearchTask
) -> None:
    proposal = task.revision_proposal
    if proposal is None:
        raise OpenAIClinicalError("La demande à l'assistant est absente.")
    credential = PersonalOpenAICredential.objects.filter(
        user=task.requested_by,
        status=PersonalOpenAICredential.Status.VERIFIED,
    ).first()
    if credential is None:
        raise OpenAIClinicalError(
            "La connexion OpenAI personnelle n’est plus disponible."
        )
    api_key = decrypt_api_key(credential)
    explanation = None
    revision = None
    if proposal.request_kind == ClinicalRevisionProposal.RequestKind.EXPLANATION:
        explanation = generate_clinical_explanation(
            api_key=api_key,
            project_id=credential.project_id,
            source_excerpt=proposal.source_excerpt,
            instruction=proposal.instruction,
        )
    else:
        revision = generate_clinical_revision(
            api_key=api_key,
            project_id=credential.project_id,
            source_excerpt=proposal.source_excerpt,
            instruction=proposal.instruction,
        )
    with transaction.atomic():
        locked_task = _locked_claim(claim)
        if locked_task is None:
            return
        locked_proposal = ClinicalRevisionProposal.objects.select_for_update().get(
            pk=locked_task.revision_proposal_id
        )
        locked_context = StudyClinicalContext.objects.select_for_update().get(
            pk=locked_task.clinical_context_id
        )
        if (
            locked_task.input_sha256
            != clinical_research_input_digest(
                clinical_context=locked_context,
                action=locked_task.action,
                revision_proposal=locked_proposal,
            )
            or _description_digest(locked_context.clinical_description)
            != locked_proposal.source_description_sha256
        ):
            _set_finished(locked_task, status=ClinicalResearchTask.Status.STALE)
            return
        if explanation is not None:
            locked_proposal.explanation_text = explanation.explanation_text
            locked_proposal.change_summary = explanation.scope_note
        elif revision is not None:
            locked_proposal.proposed_text = revision.revised_text
            locked_proposal.change_summary = revision.change_summary
        locked_proposal.model_name = settings.OPENAI_CLINICAL_MODEL
        locked_proposal.status = ClinicalRevisionProposal.Status.READY
        locked_proposal.full_clean()
        locked_proposal.save()
        _set_finished(locked_task, status=ClinicalResearchTask.Status.SUCCEEDED)


def _execute_draft_generation(
    claim: ClaimedClinicalResearchTask, task: ClinicalResearchTask
) -> None:
    credential = PersonalOpenAICredential.objects.filter(
        user=task.requested_by,
        status=PersonalOpenAICredential.Status.VERIFIED,
    ).first()
    if credential is None:
        raise OpenAIClinicalError(
            "La connexion OpenAI personnelle n’est plus disponible."
        )
    references = _generation_references(task.clinical_context)
    api_key = decrypt_api_key(credential)
    cards = tuple(
        _prepare_reference_evidence(
            reference=reference,
            api_key=api_key,
            project_id=credential.project_id,
            clinical_context=task.clinical_context,
        )
        for reference in references
    )
    draft = generate_scientific_synthesis(
        api_key=api_key,
        project_id=credential.project_id,
        syndrome_name=task.clinical_context.syndrome_name,
        gene_symbol=task.clinical_context.gene_symbol,
        phenotype_terms=task.clinical_context.phenotype_terms,
        cards=cards,
    )
    card_payload = [card.as_dict() for card in cards]
    corpus_sha256 = hashlib.sha256(
        json.dumps(
            card_payload,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()
    with transaction.atomic():
        locked_task = _locked_claim(claim)
        if locked_task is None:
            return
        locked_context = StudyClinicalContext.objects.select_for_update().get(
            pk=locked_task.clinical_context_id
        )
        if locked_task.input_sha256 != clinical_research_input_digest(
            clinical_context=locked_context,
            action=locked_task.action,
        ):
            _set_finished(locked_task, status=ClinicalResearchTask.Status.STALE)
            return
        locked_context.clinical_description = draft.description
        locked_context.synthesis_outline = list(draft.outline)
        locked_context.synthesis_comparative_tables = comparative_tables(cards)
        locked_context.synthesis_citation_order = list(draft.citation_order)
        locked_context.synthesis_corpus_sha256 = corpus_sha256
        locked_context.status = StudyClinicalContext.Status.DRAFT
        locked_context.updated_by = locked_task.requested_by
        locked_context.validated_by = None
        locked_context.validated_at = None
        locked_context.full_clean()
        locked_context.save()
        claims_by_pmcid: dict[str, list[str]] = {}
        for claim_item in draft.claims:
            claims_by_pmcid.setdefault(claim_item.pmcid, []).append(claim_item.claim)
        for reference in StudyBibliographyReference.objects.select_for_update().filter(
            clinical_context=locked_context,
            pmcid__in=claims_by_pmcid,
        ):
            reference.claims = "\n".join(claims_by_pmcid[reference.pmcid])[:3000]
            reference.full_clean()
            reference.save(update_fields=("claims", "updated_at"))
        locked_study = Study.objects.select_for_update().get(pk=locked_task.study_id)
        advance_study_revision(
            locked_study,
            actor=locked_task.requested_by,
            action="study.clinical_draft_generated",
        )
        _set_finished(locked_task, status=ClinicalResearchTask.Status.SUCCEEDED)


def _prepare_reference_evidence(
    *,
    reference: StudyBibliographyReference,
    api_key: str,
    project_id: str,
    clinical_context: StudyClinicalContext,
) -> EvidenceCard:
    """Prépare puis conserve une fiche de lecture réutilisable."""
    sections = tuple(
        {
            "name": str(section.get("name", "")),
            "text": str(section.get("text", "")),
        }
        for section in reference.full_text_sections
        if isinstance(section, dict)
    )
    input_scope = "FULL_TEXT"
    source_sha256 = reference.full_text_sha256
    license_name = reference.full_text_license
    word_count = reference.full_text_word_count
    retrieved_at = reference.full_text_retrieved_at
    if (
        reference.full_text_status
        != StudyBibliographyReference.FullTextStatus.AVAILABLE
    ):
        try:
            full_text = fetch_pmc_full_text(reference.pmcid)
        except PMCFullTextError:
            input_scope = "ABSTRACT_ONLY"
            sections = ()
            source_sha256 = hashlib.sha256(
                reference.abstract.encode("utf-8")
            ).hexdigest()
            license_name = ""
            word_count = len(reference.abstract.split())
            retrieved_at = timezone.now()
        else:
            sections = tuple(
                {"name": section.name, "text": section.text}
                for section in full_text.sections
            )
            source_sha256 = full_text.content_sha256
            license_name = full_text.license_name
            word_count = full_text.word_count
            retrieved_at = timezone.now()
    if reference.evidence_card and reference.evidence_card_sha256 == source_sha256:
        return evidence_card_from_dict(reference.evidence_card)
    document = ArticleDocument(
        pmcid=reference.pmcid,
        title=reference.title,
        abstract=reference.abstract,
        input_scope=input_scope,
        sections=sections,
    )
    card = extract_evidence_card(
        api_key=api_key,
        project_id=project_id,
        syndrome_name=clinical_context.syndrome_name,
        gene_symbol=clinical_context.gene_symbol,
        document=document,
    )
    with transaction.atomic():
        locked_reference = StudyBibliographyReference.objects.select_for_update().get(
            pk=reference.pk
        )
        locked_reference.full_text_status = (
            StudyBibliographyReference.FullTextStatus.AVAILABLE
            if input_scope == "FULL_TEXT"
            else StudyBibliographyReference.FullTextStatus.ABSTRACT_ONLY
        )
        locked_reference.full_text_license = license_name
        locked_reference.full_text_sections = list(sections)
        locked_reference.full_text_sha256 = source_sha256
        locked_reference.full_text_word_count = word_count
        locked_reference.full_text_retrieved_at = retrieved_at
        locked_reference.synthesis_role = card.role
        locked_reference.evidence_card = card.as_dict()
        locked_reference.evidence_card_sha256 = source_sha256
        locked_reference.full_clean()
        locked_reference.save()
    return card


def _apply_publications(
    claim: ClaimedClinicalResearchTask,
    publications: tuple[OpenAccessPublication, ...],
    *,
    safe_diagnostic: str = "",
) -> None:
    with transaction.atomic():
        task = _locked_claim(claim)
        if task is None:
            return
        context = StudyClinicalContext.objects.select_for_update().get(
            pk=task.clinical_context_id
        )
        if task.input_sha256 != clinical_research_input_digest(
            clinical_context=context,
            action=task.action,
        ):
            _set_finished(task, status=ClinicalResearchTask.Status.STALE)
            return
        now = timezone.now()
        changed = False
        refreshed_reference_ids: set[int] = set()
        for order, publication in enumerate(publications):
            reference = (
                StudyBibliographyReference.objects.select_for_update()
                .filter(study=task.study)
                .filter(Q(pmcid=publication.pmcid) | Q(pmid=publication.pmid))
                .first()
            )
            if reference is None:
                reference = StudyBibliographyReference(
                    organization=task.organization,
                    study=task.study,
                    clinical_context=context,
                )
            elif not reference.is_in_current_corpus:
                reference.synthesis_role = (
                    StudyBibliographyReference.SynthesisRole.GENERAL_SYNDROME
                )
                reference.evidence_card = {}
                reference.evidence_card_sha256 = ""
                reference.claims = ""
            if SOURCE_EUROPE_PMC in publication.discovery_sources:
                reference.provider = StudyBibliographyReference.Provider.EUROPE_PMC
                reference.provider_identifier = publication.pmcid
            else:
                reference.provider = StudyBibliographyReference.Provider.PUBMED
                reference.provider_identifier = publication.pmid
            reference.discovery_sources = list(
                dict.fromkeys(
                    reference.discovery_sources + list(publication.discovery_sources)
                )
            )
            reference.title = publication.title
            reference.authors = publication.authors
            reference.publication_year = publication.publication_year
            reference.pmid = publication.pmid
            reference.pmcid = publication.pmcid
            reference.doi = publication.doi
            reference.abstract = publication.abstract
            reference.full_text_url = publication.full_text_url
            reference.verification_status = (
                StudyBibliographyReference.VerificationStatus.VERIFIED
            )
            reference.access_status = StudyBibliographyReference.AccessStatus.OPEN
            reference.publication_status = (
                StudyBibliographyReference.PublicationStatus.RETRACTED
                if publication.is_retracted
                else StudyBibliographyReference.PublicationStatus.CURRENT
            )
            if publication.is_retracted:
                reference.is_selected = False
            reference.is_in_current_corpus = True
            reference.sort_order = order
            reference.identity_checked_at = now
            reference.access_checked_at = now
            reference.full_clean()
            reference.save()
            refreshed_reference_ids.add(reference.pk)
            changed = True
        obsolete_references = (
            StudyBibliographyReference.objects.select_for_update()
            .filter(
                organization=task.organization,
                study=task.study,
                clinical_context=context,
                is_in_current_corpus=True,
            )
            .exclude(pk__in=refreshed_reference_ids)
        )
        if obsolete_references.update(
            is_in_current_corpus=False,
            is_selected=False,
            updated_at=now,
        ):
            changed = True
        if changed:
            locked_study = Study.objects.select_for_update().get(pk=task.study_id)
            advance_study_revision(
                locked_study,
                actor=task.requested_by,
                action="study.bibliography_refreshed",
            )
        _set_finished(
            task,
            status=ClinicalResearchTask.Status.SUCCEEDED,
            safe_diagnostic=safe_diagnostic,
        )


def apply_clinical_revision(
    *,
    organization: Organization,
    study: Study,
    actor: User,
    expected_revision: int,
    proposal_public_id: str,
) -> StudyClinicalContext:
    """Applique explicitement une proposition encore rattachée au texte courant."""
    with transaction.atomic():
        locked_study = lock_study_revision(
            organization=organization,
            study=study,
            expected_revision=expected_revision,
        )
        context = StudyClinicalContext.objects.select_for_update().get(
            organization=organization,
            study=locked_study,
        )
        proposal = (
            ClinicalRevisionProposal.objects.select_for_update()
            .filter(
                public_id=proposal_public_id,
                organization=organization,
                study=locked_study,
                clinical_context=context,
            )
            .first()
        )
        if proposal is None:
            raise ValidationError("Cette proposition de correction est introuvable.")
        if proposal.request_kind != ClinicalRevisionProposal.RequestKind.REVISION:
            raise ValidationError("Une explication ne peut pas modifier la synthèse.")
        if proposal.status != ClinicalRevisionProposal.Status.READY:
            raise ValidationError("Cette proposition ne peut plus être appliquée.")
        description = context.clinical_description
        if (
            _description_digest(description) != proposal.source_description_sha256
            or description[proposal.selection_start : proposal.selection_end]
            != proposal.source_excerpt
        ):
            proposal.status = ClinicalRevisionProposal.Status.STALE
            proposal.save(update_fields=("status", "updated_at"))
            raise ValidationError(
                "Le texte a changé depuis cette proposition ; relancez la correction."
            )
        context.clinical_description = "".join(
            (
                description[: proposal.selection_start],
                proposal.proposed_text,
                description[proposal.selection_end :],
            )
        )
        context.status = StudyClinicalContext.Status.DRAFT
        context.updated_by = actor
        context.validated_by = None
        context.validated_at = None
        context.full_clean()
        context.save()
        proposal.status = ClinicalRevisionProposal.Status.APPLIED
        proposal.applied_by = actor
        proposal.applied_at = timezone.now()
        proposal.full_clean()
        proposal.save()
        ClinicalRevisionProposal.objects.filter(
            organization=organization,
            study=locked_study,
            status=ClinicalRevisionProposal.Status.READY,
        ).exclude(pk=proposal.pk).update(status=ClinicalRevisionProposal.Status.STALE)
        advance_study_revision(
            locked_study,
            actor=actor,
            action="study.clinical_revision_applied",
        )
        return context


def dismiss_clinical_revision(
    *,
    organization: Organization,
    study: Study,
    actor: User,
    proposal_public_id: str,
) -> ClinicalRevisionProposal:
    """Écarte une proposition sans modifier le texte ni la révision de l'étude."""
    with transaction.atomic():
        proposal = (
            ClinicalRevisionProposal.objects.select_for_update()
            .filter(
                public_id=proposal_public_id,
                organization=organization,
                study=study,
                status=ClinicalRevisionProposal.Status.READY,
            )
            .first()
        )
        if proposal is None:
            raise ValidationError("Cette proposition ne peut plus être écartée.")
        proposal.status = ClinicalRevisionProposal.Status.DISMISSED
        proposal.dismissed_by = actor
        proposal.dismissed_at = timezone.now()
        proposal.full_clean()
        proposal.save()
        AuditEvent.objects.create(
            organization=organization,
            actor=actor,
            action="study.clinical_revision_dismissed",
            target_type="clinical_revision_proposal",
            target_id=str(proposal.public_id),
        )
        return proposal


@transaction.atomic
def _finish_task(
    claim: ClaimedClinicalResearchTask,
    *,
    status: str,
    error_code: str = "",
    safe_diagnostic: str = "",
) -> None:
    task = _locked_claim(claim)
    if task is not None:
        _set_finished(
            task,
            status=status,
            error_code=error_code,
            safe_diagnostic=safe_diagnostic,
        )


def _locked_claim(
    claim: ClaimedClinicalResearchTask,
) -> ClinicalResearchTask | None:
    return (
        ClinicalResearchTask.objects.select_for_update()
        .filter(
            pk=claim.task_id,
            status=ClinicalResearchTask.Status.LEASED,
            lease_token=claim.lease_token,
        )
        .first()
    )


def _set_finished(
    task: ClinicalResearchTask,
    *,
    status: str,
    error_code: str = "",
    safe_diagnostic: str = "",
) -> None:
    if task.revision_proposal_id and status in (
        ClinicalResearchTask.Status.FAILED,
        ClinicalResearchTask.Status.STALE,
    ):
        proposal_status = (
            ClinicalRevisionProposal.Status.FAILED
            if status == ClinicalResearchTask.Status.FAILED
            else ClinicalRevisionProposal.Status.STALE
        )
        ClinicalRevisionProposal.objects.filter(
            pk=task.revision_proposal_id,
            status=ClinicalRevisionProposal.Status.PENDING,
        ).update(status=proposal_status, updated_at=timezone.now())
    task.status = status
    task.error_code = error_code
    task.safe_diagnostic = safe_diagnostic[:600]
    task.lease_token = None
    task.lease_expires_at = None
    task.finished_at = timezone.now()
    task.save(
        update_fields=(
            "status",
            "error_code",
            "safe_diagnostic",
            "lease_token",
            "lease_expires_at",
            "finished_at",
            "updated_at",
        )
    )
    AuditEvent.objects.create(
        organization=task.organization,
        actor=task.requested_by,
        action="study.clinical_research_finished",
        target_type="clinical_research_task",
        target_id=str(task.public_id),
        outcome=status,
    )
