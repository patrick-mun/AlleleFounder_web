"""Services transactionnels pour les sources et preuves explicites."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePath

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from allelefounder.accounts.models import Organization, User
from allelefounder.studies.models import Individual, Study, TargetVariant
from allelefounder.studies.services import (
    advance_study_revision,
    lock_study_revision,
)

from .inspection import EvidenceInspectionError, inspect_uploaded_evidence
from .models import IndividualSource, SourceFile, TargetGenotypeEvidence
from .scanning import ScanResult, get_evidence_scanner
from .storage import EvidenceStorageError, get_evidence_storage

FORBIDDEN_GENOTYPE_PROVENANCE = frozenset(
    {"clinical", "clinical_status", "family", "group", "group_label", "phenotype"}
)


@dataclass(frozen=True)
class UploadOutcome:
    accepted: bool
    display_name: str
    message: str


@transaction.atomic
def upload_source_files(
    *,
    organization: Organization,
    study: Study,
    actor: User,
    expected_revision: int,
    uploads: list[object],
) -> list[UploadOutcome]:
    """Inspecte, stocke et trace un dépôt multiple sans analyser son génotype."""
    locked = lock_study_revision(
        organization=organization, study=study, expected_revision=expected_revision
    )
    outcomes: list[UploadOutcome] = []
    accepted_count = 0
    for upload in uploads:
        original_name = getattr(upload, "name", "")
        try:
            inspection = inspect_uploaded_evidence(upload)  # type: ignore[arg-type]
        except EvidenceInspectionError as error:
            SourceFile.objects.create(
                organization=organization,
                study=locked,
                original_name=_safe_rejected_name(original_name),
                status=SourceFile.Status.REJECTED,
                error_code=error.code,
                uploaded_by=actor,
            )
            outcomes.append(
                UploadOutcome(False, _safe_rejected_name(original_name), error.message)
            )
            continue

        source = SourceFile(
            organization=organization,
            study=locked,
            original_name=inspection.display_name,
            declared_content_type=inspection.declared_content_type,
            detected_format=inspection.detected_format,
            uploaded_by=actor,
        )
        source.full_clean(exclude=("storage_key",))
        source.save()
        receipt = None
        try:
            receipt = get_evidence_storage().store(
                upload=upload,  # type: ignore[arg-type]
                organization_id=organization.public_id,
                study_id=locked.public_id,
                source_id=source.public_id,
            )
            scan_result = get_evidence_scanner().scan(receipt)
            source.storage_key = receipt.storage_key
            source.sha256 = receipt.sha256
            source.size_bytes = receipt.size_bytes
            source.scan_status = scan_result.value
            source.suggested_individual = _suggest_individual(
                locked, inspection.display_name
            )
            if scan_result is ScanResult.SIMULATED_CLEAN:
                source.status = SourceFile.Status.VALIDATED
                source.validated_at = timezone.now()
                accepted = True
                message = "Dépôt technique accepté (scan local simulé)."
                accepted_count += 1
            else:
                source.status = SourceFile.Status.REJECTED
                source.error_code = "SCAN_UNAVAILABLE"
                accepted = False
                message = "Le contrôle antimalware n’est pas disponible."
            source.full_clean()
            source.save()
            outcomes.append(UploadOutcome(accepted, source.original_name, message))
        except (EvidenceStorageError, OSError):
            source.status = SourceFile.Status.REJECTED
            source.error_code = "STORAGE_FAILURE"
            source.save(update_fields=("status", "error_code"))
            outcomes.append(
                UploadOutcome(False, source.original_name, "Le stockage a échoué.")
            )

    if accepted_count:
        advance_study_revision(locked, actor=actor, action="study.sources_uploaded")
    return outcomes


@transaction.atomic
def assign_source(
    *,
    organization: Organization,
    study: Study,
    source: SourceFile,
    individual: Individual,
    actor: User,
    expected_revision: int,
) -> IndividualSource:
    locked = lock_study_revision(
        organization=organization, study=study, expected_revision=expected_revision
    )
    current_source = (
        SourceFile.objects.select_for_update()
        .filter(pk=source.pk, study=locked, status=SourceFile.Status.VALIDATED)
        .first()
    )
    current_individual = (
        Individual.objects.select_for_update()
        .filter(pk=individual.pk, study=locked)
        .first()
    )
    if current_source is None or current_individual is None:
        raise ValidationError("La source ou l’individu n’est pas accessible.")
    assignment_method = IndividualSource.AssignmentMethod.MANUAL
    if current_source.suggested_individual_id == current_individual.pk:
        assignment_method = IndividualSource.AssignmentMethod.SUGGESTION_CONFIRMED
    link = IndividualSource(
        organization=organization,
        study=locked,
        individual=current_individual,
        source_file=current_source,
        assignment_method=assignment_method,
        confirmed_by=actor,
    )
    try:
        link.full_clean()
        link.save()
    except IntegrityError as error:
        raise ValidationError(
            "Cette source ou cet individu possède déjà un rattachement actif."
        ) from error
    advance_study_revision(locked, actor=actor, action="study.source_assigned")
    return link


@transaction.atomic
def deactivate_source_link(
    *,
    organization: Organization,
    study: Study,
    link: IndividualSource,
    actor: User,
    expected_revision: int,
) -> None:
    locked = lock_study_revision(
        organization=organization, study=study, expected_revision=expected_revision
    )
    current = (
        IndividualSource.objects.select_for_update()
        .filter(pk=link.pk, study=locked, is_active=True)
        .first()
    )
    if current is None:
        raise ValidationError("Ce rattachement n’est pas accessible ou déjà retiré.")
    current.is_active = False
    current.deactivated_at = timezone.now()
    current.save(update_fields=("is_active", "deactivated_at"))
    TargetGenotypeEvidence.objects.filter(
        individual_source=current, is_active=True
    ).update(is_active=False, deactivated_at=timezone.now())
    advance_study_revision(locked, actor=actor, action="study.source_unassigned")


@transaction.atomic
def save_genotype_evidence(
    *,
    organization: Organization,
    study: Study,
    individual: Individual,
    actor: User,
    expected_revision: int,
    values: dict[str, str],
) -> TargetGenotypeEvidence:
    locked = lock_study_revision(
        organization=organization, study=study, expected_revision=expected_revision
    )
    current_individual = (
        Individual.objects.select_for_update()
        .filter(pk=individual.pk, study=locked)
        .first()
    )
    target = TargetVariant.objects.filter(study=locked).first()
    if current_individual is None or target is None:
        raise ValidationError("L’individu ou la variante cible n’est pas accessible.")
    link = (
        IndividualSource.objects.select_for_update()
        .filter(individual=current_individual, is_active=True)
        .first()
    )
    if link is None:
        raise ValidationError("Rattachez d’abord une source validée à cet individu.")
    genotype = values["genotype"].upper().replace("|", "/")
    if values["genotype_source"].casefold() in FORBIDDEN_GENOTYPE_PROVENANCE:
        raise ValidationError(
            {
                "genotype_source": (
                    "Le statut clinique, le groupe et la famille ne sont jamais "
                    "des sources de génotype."
                )
            }
        )
    alleles = genotype.split("/")
    if len(alleles) != 2 or any(
        allele not in {target.ref, target.alt} for allele in alleles
    ):
        raise ValidationError(
            {"genotype": f"Utilisez deux allèles parmi {target.ref} et {target.alt}."}
        )
    previous = (
        TargetGenotypeEvidence.objects.select_for_update()
        .filter(individual=current_individual, is_active=True)
        .first()
    )
    version = 1
    if previous is not None:
        version = previous.version + 1
        previous.is_active = False
        previous.deactivated_at = timezone.now()
        previous.save(update_fields=("is_active", "deactivated_at"))
    evidence = TargetGenotypeEvidence(
        organization=organization,
        study=locked,
        individual=current_individual,
        individual_source=link,
        version=version,
        recorded_by=actor,
        **values,
    )
    evidence.genotype = genotype
    evidence.full_clean()
    evidence.save()
    advance_study_revision(locked, actor=actor, action="study.genotype_recorded")
    return evidence


def _suggest_individual(study: Study, display_name: str) -> Individual | None:
    stem = PurePath(display_name).stem.casefold()
    matches = list(study.individuals.filter(sample_id__iexact=stem)[:2])
    return matches[0] if len(matches) == 1 else None


def _safe_rejected_name(name: str) -> str:
    if (
        name
        and len(name) <= 180
        and not any(token in name for token in ("/", "\\", ".."))
    ):
        return name
    return "Dépôt rejeté"
