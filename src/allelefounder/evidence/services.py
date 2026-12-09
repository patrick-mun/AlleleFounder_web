"""Services transactionnels pour les références ACPA et preuves explicites."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from allelefounder.accounts.models import Organization, User
from allelefounder.studies.models import (
    BiologicalSample,
    Family,
    Individual,
    SampleExternalIdentifier,
    Study,
    TargetVariant,
)
from allelefounder.studies.services import (
    advance_study_revision,
    ensure_primary_sample,
    lock_study_revision,
    record_sample_external_identifier,
)

from .inspection import inspect_uploaded_evidence
from .models import (
    IndividualSource,
    SampleSourceAssignment,
    SourceFile,
    SourceQualificationEvent,
    TargetGenotypeEvidence,
)
from .qualification import (
    QUALIFICATION_VERSION,
    SourceQualificationFailure,
    qualify_acpa_content,
    read_verified_source,
    verify_accepted_materialization,
)
from .scanning import ScanResult, get_evidence_scanner
from .storage import EvidenceStorageError, StorageReceipt, get_evidence_storage

FORBIDDEN_GENOTYPE_PROVENANCE = frozenset(
    {"clinical", "clinical_status", "family", "group", "group_label", "phenotype"}
)


@dataclass(frozen=True)
class SourceQualificationResult:
    """Résultat sûr d'une qualification demandée par un analyste."""

    accepted: bool
    code: str
    message: str


def save_individual_with_upload(
    *,
    organization: Organization,
    study: Study,
    family: Family,
    individual: Individual | None,
    actor: User,
    expected_revision: int,
    values: Mapping[str, Any],
    source_upload: Any | None,
    external_identifier_values: Mapping[str, Any] | None = None,
) -> Individual:
    """Enregistre l'individu, son échantillon et une éventuelle source."""
    receipt: StorageReceipt | None = None
    storage = None
    try:
        with transaction.atomic():
            locked = lock_study_revision(
                organization=organization,
                study=study,
                expected_revision=expected_revision,
            )
            locked_family = (
                Family.objects.select_for_update()
                .filter(pk=family.pk, study=locked)
                .first()
            )
            if locked_family is None:
                raise ValidationError("La famille n’appartient pas à cette étude.")
            if individual is None:
                current = Individual(study=locked, family=locked_family, **values)
                action = (
                    "study.individual_and_source_added"
                    if source_upload is not None
                    else "study.individual_added"
                )
            else:
                current = (
                    Individual.objects.select_for_update()
                    .filter(pk=individual.pk, study=locked, family=locked_family)
                    .first()
                )
                if current is None:
                    raise ValidationError(
                        "L’individu n’appartient pas à cette famille."
                    )
                for field, value in values.items():
                    setattr(current, field, value)
                action = (
                    "study.individual_and_source_updated"
                    if source_upload is not None
                    else "study.individual_updated"
                )
            current.full_clean()
            current.save()
            sample = ensure_primary_sample(
                organization=organization,
                study=locked,
                individual=current,
            )
            record_sample_external_identifier(
                organization=organization,
                study=locked,
                sample=sample,
                actor=actor,
                values=external_identifier_values,
            )
            if source_upload is not None:
                inspection = inspect_uploaded_evidence(source_upload)
                source = SourceFile(
                    organization=organization,
                    study=locked,
                    original_name=inspection.display_name,
                    storage_backend=SourceFile.StorageBackend.MANAGED_UPLOAD,
                    declared_content_type=inspection.declared_content_type,
                    detected_format=inspection.detected_format,
                    registered_by=actor,
                )
                source.full_clean(exclude=("storage_key",))
                source.save()
                storage = get_evidence_storage()
                receipt = storage.store(
                    upload=source_upload,
                    organization_id=organization.public_id,
                    study_id=locked.public_id,
                    source_id=source.public_id,
                )
                if (
                    get_evidence_scanner().scan(receipt)
                    is not ScanResult.SIMULATED_CLEAN
                ):
                    raise ValidationError(
                        {
                            "source_file": (
                                "Le contrôle technique du fichier est indisponible."
                            )
                        }
                    )
                source.storage_key = receipt.storage_key
                source.sha256 = receipt.sha256
                source.size_bytes = receipt.size_bytes
                source.status = SourceFile.Status.VALIDATED
                source.scan_status = SourceFile.ScanStatus.SIMULATED_CLEAN
                source.qualification_status = (
                    SourceFile.QualificationStatus.SECURITY_SCANNED
                )
                source.validated_at = timezone.now()
                source.full_clean()
                source.save()
                _record_initial_qualification(
                    source=source,
                    receipt=receipt,
                    actor=actor,
                )
                _create_assignment_proposal(
                    organization=organization,
                    study=locked,
                    sample=sample,
                    actor=actor,
                    source=source,
                )
            advance_study_revision(locked, actor=actor, action=action)
    except EvidenceStorageError as error:
        raise ValidationError({"source_file": str(error)}) from error
    except Exception:
        if receipt is not None and storage is not None:
            storage.delete(receipt.storage_key)
        raise
    return current


def _create_assignment_proposal(
    *,
    organization: Organization,
    study: Study,
    sample: BiologicalSample | None,
    actor: User,
    source: SourceFile,
) -> SampleSourceAssignment:
    duplicate_exists = (
        SourceFile.objects.select_for_update()
        .filter(study=study, sha256=source.sha256)
        .exclude(pk=source.pk)
        .exists()
    )
    matched_identifier = None
    status = SampleSourceAssignment.Status.UNASSIGNED
    method = SampleSourceAssignment.AssignmentMethod.MANUAL
    conflict_code = ""
    if duplicate_exists:
        status = SampleSourceAssignment.Status.CONFLICT
        conflict_code = SampleSourceAssignment.ConflictCode.DUPLICATE_CONTENT
    elif sample is not None:
        status = SampleSourceAssignment.Status.PENDING_CONFIRMATION
        method = SampleSourceAssignment.AssignmentMethod.SAMPLE_PRESELECTED
    else:
        matches = _external_identifier_matches(study, source.original_name)
        matched_samples = {match.sample_id for match in matches}
        if len(matched_samples) > 1:
            status = SampleSourceAssignment.Status.CONFLICT
            conflict_code = (
                SampleSourceAssignment.ConflictCode.MULTIPLE_EXTERNAL_MATCHES
            )
        elif len(matched_samples) == 1:
            matched_identifier = matches[0]
            sample = matched_identifier.sample
            status = SampleSourceAssignment.Status.PENDING_CONFIRMATION
            method = SampleSourceAssignment.AssignmentMethod.EXTERNAL_IDENTIFIER
    assignment = SampleSourceAssignment(
        organization=organization,
        study=study,
        sample=sample,
        source_file=source,
        status=status,
        assignment_method=method,
        matched_external_identifier=matched_identifier,
        conflict_code=conflict_code,
        proposed_by=actor,
    )
    assignment.full_clean()
    assignment.save()
    return assignment


def _external_identifier_matches(
    study: Study, original_name: str
) -> list[SampleExternalIdentifier]:
    """Retourne les références exactes du nom, sans en faire une identité."""
    candidate = Path(original_name).stem.casefold()
    return [
        identifier
        for identifier in SampleExternalIdentifier.objects.filter(
            study=study,
            is_active=True,
            sample__is_active=True,
        ).select_related("sample")
        if identifier.value.casefold() == candidate
    ]


def upload_source_files(
    *,
    organization: Organization,
    study: Study,
    actor: User,
    expected_revision: int,
    uploads: list[Any],
) -> list[SampleSourceAssignment]:
    """Stocke un lot et crée des rapprochements qui restent à confirmer."""
    receipts: list[StorageReceipt] = []
    storage = None
    try:
        with transaction.atomic():
            locked = lock_study_revision(
                organization=organization,
                study=study,
                expected_revision=expected_revision,
            )
            storage = get_evidence_storage()
            assignments = []
            for upload in uploads:
                inspection = inspect_uploaded_evidence(upload)
                source = SourceFile(
                    organization=organization,
                    study=locked,
                    original_name=inspection.display_name,
                    storage_backend=SourceFile.StorageBackend.MANAGED_UPLOAD,
                    declared_content_type=inspection.declared_content_type,
                    detected_format=inspection.detected_format,
                    registered_by=actor,
                )
                source.full_clean(exclude=("storage_key",))
                source.save()
                receipt = storage.store(
                    upload=upload,
                    organization_id=organization.public_id,
                    study_id=locked.public_id,
                    source_id=source.public_id,
                )
                receipts.append(receipt)
                if (
                    get_evidence_scanner().scan(receipt)
                    is not ScanResult.SIMULATED_CLEAN
                ):
                    raise ValidationError(
                        {
                            "files": (
                                "Le contrôle technique d’un fichier est indisponible."
                            )
                        }
                    )
                source.storage_key = receipt.storage_key
                source.sha256 = receipt.sha256
                source.size_bytes = receipt.size_bytes
                source.status = SourceFile.Status.VALIDATED
                source.scan_status = SourceFile.ScanStatus.SIMULATED_CLEAN
                source.qualification_status = (
                    SourceFile.QualificationStatus.SECURITY_SCANNED
                )
                source.validated_at = timezone.now()
                source.full_clean()
                source.save()
                _record_initial_qualification(
                    source=source,
                    receipt=receipt,
                    actor=actor,
                )
                assignments.append(
                    _create_assignment_proposal(
                        organization=organization,
                        study=locked,
                        sample=None,
                        actor=actor,
                        source=source,
                    )
                )
            advance_study_revision(
                locked,
                actor=actor,
                action="study.sources_uploaded",
            )
            return assignments
    except EvidenceStorageError as error:
        raise ValidationError({"files": str(error)}) from error
    except Exception:
        if storage is not None:
            for receipt in receipts:
                storage.delete(receipt.storage_key)
        raise


def _record_initial_qualification(
    *, source: SourceFile, receipt: StorageReceipt, actor: User
) -> None:
    """Trace les garanties déjà acquises pendant le téléversement géré."""
    for stage, message in (
        (
            SourceFile.QualificationStatus.UPLOADED,
            "Le flux a été reçu dans le stockage géré.",
        ),
        (
            SourceFile.QualificationStatus.STORAGE_VERIFIED,
            "La taille et l’empreinte du stockage ont été vérifiées.",
        ),
        (
            SourceFile.QualificationStatus.SECURITY_SCANNED,
            "Le contrôle de sécurité configuré a été effectué.",
        ),
    ):
        _record_qualification_event(
            source=source,
            actor=actor,
            stage=stage,
            outcome=SourceQualificationEvent.Outcome.PASSED,
            message=message,
            observed_sha256=receipt.sha256,
            observed_size_bytes=receipt.size_bytes,
        )


def qualify_confirmed_source(
    *,
    organization: Organization,
    study: Study,
    assignment: SampleSourceAssignment,
    actor: User,
    expected_revision: int,
) -> SourceQualificationResult:
    """Qualifie une source confirmée et trace chaque contrôle sans valeur génétique."""
    with transaction.atomic():
        locked = lock_study_revision(
            organization=organization,
            study=study,
            expected_revision=expected_revision,
        )
        current = (
            SampleSourceAssignment.objects.select_for_update(of=("self",))
            .select_related("sample", "source_file__study")
            .filter(
                pk=assignment.pk,
                organization=organization,
                study=locked,
                status=SampleSourceAssignment.Status.CONFIRMED,
                is_active=True,
                sample__is_active=True,
            )
            .first()
        )
        if current is None:
            raise ValidationError(
                "Seule une affectation active confirmée peut être qualifiée."
            )
        source = (
            SourceFile.objects.select_for_update()
            .select_related("study")
            .get(pk=current.source_file_id)
        )
        if source.is_accepted_for_snapshot:
            try:
                verify_accepted_materialization(source)
            except SourceQualificationFailure as failure:
                return _reject_source_qualification(
                    source=source,
                    actor=actor,
                    failure=failure,
                    study=locked,
                )
            return SourceQualificationResult(
                accepted=True,
                code="ALREADY_ACCEPTED",
                message="La source est déjà acceptée pour un instantané.",
            )

        try:
            content = read_verified_source(source)
            _record_qualification_event(
                source=source,
                actor=actor,
                stage=SourceFile.QualificationStatus.STORAGE_VERIFIED,
                outcome=SourceQualificationEvent.Outcome.PASSED,
                message="La taille et l’empreinte stockées ont été relues.",
                observed_sha256=source.sha256,
                observed_size_bytes=source.size_bytes,
            )
            if source.scan_status not in {
                SourceFile.ScanStatus.SIMULATED_CLEAN,
                SourceFile.ScanStatus.REFERENCE_VERIFIED,
            }:
                raise SourceQualificationFailure(
                    stage=SourceFile.QualificationStatus.SECURITY_SCANNED,
                    code="SECURITY_SCAN_REQUIRED",
                    message="Le contrôle de sécurité de la source est incomplet.",
                )
            _record_qualification_event(
                source=source,
                actor=actor,
                stage=SourceFile.QualificationStatus.SECURITY_SCANNED,
                outcome=SourceQualificationEvent.Outcome.PASSED,
                message="Le contrôle de sécurité configuré est valide.",
            )
            qualified = qualify_acpa_content(
                content,
                expected_assembly=locked.assembly,
            )
        except SourceQualificationFailure as failure:
            if failure.stage == SourceFile.QualificationStatus.CONTENT_PARSED:
                _record_qualification_event(
                    source=source,
                    actor=actor,
                    stage=SourceFile.QualificationStatus.FORMAT_RECOGNIZED,
                    outcome=SourceQualificationEvent.Outcome.PASSED,
                    message="Le format tabulé et l’encodage ACPA ont été reconnus.",
                )
            return _reject_source_qualification(
                source=source,
                actor=actor,
                failure=failure,
                study=locked,
            )

        _record_qualification_event(
            source=source,
            actor=actor,
            stage=SourceFile.QualificationStatus.FORMAT_RECOGNIZED,
            outcome=SourceQualificationEvent.Outcome.PASSED,
            message="Le format tabulé et l’encodage ACPA ont été reconnus.",
        )
        _record_qualification_event(
            source=source,
            actor=actor,
            stage=SourceFile.QualificationStatus.CONTENT_PARSED,
            outcome=SourceQualificationEvent.Outcome.PASSED,
            message="Les métadonnées, colonnes et lignes ACPA sont lisibles.",
        )
        _record_qualification_event(
            source=source,
            actor=actor,
            stage=SourceFile.QualificationStatus.SAMPLE_CONSISTENT,
            outcome=SourceQualificationEvent.Outcome.PASSED,
            message=("L’affectation fichier–échantillon a été confirmée humainement."),
        )
        source.qualification_status = (
            SourceFile.QualificationStatus.ACCEPTED_FOR_SNAPSHOT
        )
        source.qualification_version = QUALIFICATION_VERSION
        source.array_type = qualified.array_type
        source.genomic_build = qualified.genomic_build
        source.row_count = qualified.row_count
        source.materialized_sha256 = qualified.materialized_sha256
        source.materialized_size_bytes = qualified.materialized_size_bytes
        source.status = SourceFile.Status.VALIDATED
        source.error_code = ""
        source.qualified_by = actor
        source.qualified_at = timezone.now()
        source.full_clean()
        source.save()
        _record_qualification_event(
            source=source,
            actor=actor,
            stage=SourceFile.QualificationStatus.ACCEPTED_FOR_SNAPSHOT,
            outcome=SourceQualificationEvent.Outcome.PASSED,
            message="La source est acceptée pour la compilation d’un nouveau gel.",
            observed_sha256=source.materialized_sha256,
            observed_size_bytes=source.materialized_size_bytes,
        )
        advance_study_revision(
            locked,
            actor=actor,
            action="study.source_qualified",
        )
        return SourceQualificationResult(
            accepted=True,
            code="ACCEPTED_FOR_SNAPSHOT",
            message="La source ACPA est acceptée pour un instantané.",
        )


def _reject_source_qualification(
    *,
    source: SourceFile,
    actor: User,
    failure: SourceQualificationFailure,
    study: Study,
) -> SourceQualificationResult:
    source.status = SourceFile.Status.REJECTED
    source.error_code = failure.code
    source.qualification_status = _last_successful_stage(failure.stage)
    source.qualification_version = ""
    source.array_type = ""
    source.genomic_build = ""
    source.row_count = None
    source.materialized_sha256 = ""
    source.materialized_size_bytes = 0
    source.qualified_by = None
    source.qualified_at = None
    source.full_clean()
    source.save()
    _record_qualification_event(
        source=source,
        actor=actor,
        stage=failure.stage,
        outcome=SourceQualificationEvent.Outcome.FAILED,
        code=failure.code,
        message=failure.message,
    )
    advance_study_revision(
        study,
        actor=actor,
        action="study.source_qualification_failed",
    )
    return SourceQualificationResult(
        accepted=False,
        code=failure.code,
        message=failure.message,
    )


def _last_successful_stage(failed_stage: str) -> str:
    previous = {
        SourceFile.QualificationStatus.STORAGE_VERIFIED: (
            SourceFile.QualificationStatus.UPLOADED
        ),
        SourceFile.QualificationStatus.SECURITY_SCANNED: (
            SourceFile.QualificationStatus.STORAGE_VERIFIED
        ),
        SourceFile.QualificationStatus.FORMAT_RECOGNIZED: (
            SourceFile.QualificationStatus.SECURITY_SCANNED
        ),
        SourceFile.QualificationStatus.CONTENT_PARSED: (
            SourceFile.QualificationStatus.FORMAT_RECOGNIZED
        ),
        SourceFile.QualificationStatus.SAMPLE_CONSISTENT: (
            SourceFile.QualificationStatus.CONTENT_PARSED
        ),
        SourceFile.QualificationStatus.ACCEPTED_FOR_SNAPSHOT: (
            SourceFile.QualificationStatus.SAMPLE_CONSISTENT
        ),
    }
    return previous.get(failed_stage, SourceFile.QualificationStatus.UPLOADED)


def _record_qualification_event(
    *,
    source: SourceFile,
    actor: User,
    stage: str,
    outcome: str,
    message: str,
    code: str = "",
    observed_sha256: str = "",
    observed_size_bytes: int | None = None,
) -> SourceQualificationEvent:
    event = SourceQualificationEvent(
        organization=source.organization,
        study=source.study,
        source_file=source,
        stage=stage,
        outcome=outcome,
        diagnostic_code=code,
        safe_message=message,
        observed_sha256=observed_sha256,
        observed_size_bytes=observed_size_bytes,
        actor=actor,
    )
    event.full_clean()
    event.save()
    return event


@transaction.atomic
def confirm_sample_source_assignment(
    *,
    organization: Organization,
    study: Study,
    assignment: SampleSourceAssignment,
    sample: BiologicalSample,
    actor: User,
    expected_revision: int,
) -> SampleSourceAssignment:
    """Confirme humainement un rapprochement et maintient le pont historique."""
    locked = lock_study_revision(
        organization=organization,
        study=study,
        expected_revision=expected_revision,
    )
    current = (
        SampleSourceAssignment.objects.select_for_update(of=("self",))
        .select_related("source_file", "sample", "matched_external_identifier")
        .filter(pk=assignment.pk, study=locked, is_active=True)
        .first()
    )
    current_sample = (
        BiologicalSample.objects.select_for_update()
        .select_related("individual")
        .filter(pk=sample.pk, study=locked, organization=organization, is_active=True)
        .first()
    )
    if current is None or current_sample is None:
        raise ValidationError(
            "Ce rapprochement ou cet échantillon n’est pas accessible."
        )
    if current.status == SampleSourceAssignment.Status.CONFLICT:
        raise ValidationError(
            "Résolvez ou retirez ce conflit avant de confirmer une affectation."
        )
    if current.status == SampleSourceAssignment.Status.CONFIRMED:
        raise ValidationError("Cette affectation est déjà confirmée.")
    duplicate = (
        SampleSourceAssignment.objects.select_for_update()
        .filter(
            study=locked,
            status=SampleSourceAssignment.Status.CONFIRMED,
            is_active=True,
            source_file__sha256=current.source_file.sha256,
        )
        .exclude(pk=current.pk)
        .exists()
    )
    if duplicate:
        raise ValidationError("Ce contenu est déjà affecté dans cette étude.")

    replaced = (
        SampleSourceAssignment.objects.select_for_update()
        .filter(
            sample=current_sample,
            status=SampleSourceAssignment.Status.CONFIRMED,
            is_active=True,
        )
        .exclude(pk=current.pk)
        .first()
    )
    if replaced is not None:
        _deactivate_assignment_record(
            replaced,
            actor=actor,
            reason=SampleSourceAssignment.DeactivationReason.REPLACED,
        )
    now = timezone.now()
    current.sample = current_sample
    current.status = SampleSourceAssignment.Status.CONFIRMED
    current.confirmed_by = actor
    current.confirmed_at = now
    current.conflict_code = ""
    current.supersedes = replaced
    if current.matched_external_identifier_id and (
        current.matched_external_identifier.sample_id != current_sample.pk
        or not current.matched_external_identifier.is_active
    ):
        current.matched_external_identifier = None
        current.assignment_method = SampleSourceAssignment.AssignmentMethod.MANUAL
    current.full_clean()
    current.save()
    _replace_compatibility_link(
        organization=organization,
        study=locked,
        sample=current_sample,
        assignment=current,
        actor=actor,
    )
    advance_study_revision(
        locked,
        actor=actor,
        action="study.sample_source_confirmed",
    )
    return current


def _replace_compatibility_link(
    *,
    organization: Organization,
    study: Study,
    sample: BiologicalSample,
    assignment: SampleSourceAssignment,
    actor: User,
) -> None:
    foreign_link = (
        IndividualSource.objects.select_for_update()
        .filter(source_file=assignment.source_file, is_active=True)
        .exclude(individual=sample.individual)
        .first()
    )
    if foreign_link is not None:
        raise ValidationError("Cette source reste affectée à un autre échantillon.")
    current_link = (
        IndividualSource.objects.select_for_update()
        .filter(individual=sample.individual, is_active=True)
        .first()
    )
    if current_link is not None:
        _deactivate_compatibility_link(current_link)
    method = IndividualSource.AssignmentMethod.MANUAL
    if assignment.matched_external_identifier_id:
        method = IndividualSource.AssignmentMethod.SUGGESTION_CONFIRMED
    link = IndividualSource(
        organization=organization,
        study=study,
        individual=sample.individual,
        source_file=assignment.source_file,
        assignment_method=method,
        confirmed_by=actor,
    )
    link.full_clean()
    link.save()


def _deactivate_compatibility_link(link: IndividualSource) -> None:
    now = timezone.now()
    link.is_active = False
    link.deactivated_at = now
    link.save(update_fields=("is_active", "deactivated_at"))
    TargetGenotypeEvidence.objects.filter(
        individual_source=link,
        is_active=True,
    ).update(is_active=False, deactivated_at=now)


def _deactivate_assignment_record(
    assignment: SampleSourceAssignment,
    *,
    actor: User,
    reason: str,
) -> None:
    assignment.is_active = False
    assignment.deactivated_by = actor
    assignment.deactivated_at = timezone.now()
    assignment.deactivation_reason = reason
    assignment.full_clean()
    assignment.save(
        update_fields=(
            "is_active",
            "deactivated_by",
            "deactivated_at",
            "deactivation_reason",
        )
    )


@transaction.atomic
def deactivate_sample_source_assignment(
    *,
    organization: Organization,
    study: Study,
    assignment: SampleSourceAssignment,
    actor: User,
    expected_revision: int,
) -> None:
    """Désactive un rapprochement sans supprimer son histoire ni sa source."""
    locked = lock_study_revision(
        organization=organization,
        study=study,
        expected_revision=expected_revision,
    )
    current = (
        SampleSourceAssignment.objects.select_for_update(of=("self",))
        .select_related("sample__individual")
        .filter(pk=assignment.pk, study=locked, is_active=True)
        .first()
    )
    if current is None:
        raise ValidationError("Cette affectation n’est pas accessible ou déjà retirée.")
    reason = SampleSourceAssignment.DeactivationReason.WITHDRAWN
    if current.conflict_code == SampleSourceAssignment.ConflictCode.DUPLICATE_CONTENT:
        reason = SampleSourceAssignment.DeactivationReason.DUPLICATE
    _deactivate_assignment_record(current, actor=actor, reason=reason)
    if current.sample_id:
        link = (
            IndividualSource.objects.select_for_update()
            .filter(
                individual=current.sample.individual,
                source_file=current.source_file,
                is_active=True,
            )
            .first()
        )
        if link is not None:
            _deactivate_compatibility_link(link)
    advance_study_revision(
        locked,
        actor=actor,
        action="study.sample_source_deactivated",
    )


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
    assignment = (
        SampleSourceAssignment.objects.select_for_update()
        .filter(
            sample__individual=current.individual,
            source_file=current.source_file,
            is_active=True,
        )
        .first()
    )
    if assignment is not None:
        _deactivate_assignment_record(
            assignment,
            actor=actor,
            reason=SampleSourceAssignment.DeactivationReason.WITHDRAWN,
        )
    _deactivate_compatibility_link(current)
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
        raise ValidationError("Rattachez d’abord une source vérifiée à cet individu.")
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
