"""Services transactionnels pour les références ACPA et preuves explicites."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from allelefounder.accounts.models import Organization, User
from allelefounder.studies.models import Family, Individual, Study, TargetVariant
from allelefounder.studies.services import (
    advance_study_revision,
    ensure_primary_sample,
    lock_study_revision,
    record_sample_external_identifier,
)

from .inspection import inspect_uploaded_evidence
from .models import IndividualSource, SourceFile, TargetGenotypeEvidence
from .scanning import ScanResult, get_evidence_scanner
from .storage import EvidenceStorageError, StorageReceipt, get_evidence_storage

FORBIDDEN_GENOTYPE_PROVENANCE = frozenset(
    {"clinical", "clinical_status", "family", "group", "group_label", "phenotype"}
)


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
            active_link = (
                IndividualSource.objects.select_for_update()
                .filter(individual=current, is_active=True)
                .select_related("source_file")
                .first()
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
                source.validated_at = timezone.now()
                source.full_clean()
                source.save()
                _replace_managed_source(
                    organization=organization,
                    study=locked,
                    individual=current,
                    actor=actor,
                    source=source,
                    current_link=active_link,
                )
            advance_study_revision(locked, actor=actor, action=action)
    except EvidenceStorageError as error:
        raise ValidationError({"source_file": str(error)}) from error
    except Exception:
        if receipt is not None and storage is not None:
            storage.delete(receipt.storage_key)
        raise
    return current


def _replace_managed_source(
    *,
    organization: Organization,
    study: Study,
    individual: Individual,
    actor: User,
    source: SourceFile,
    current_link: IndividualSource | None,
) -> None:
    if (
        SourceFile.objects.select_for_update()
        .filter(
            study=study,
            sha256=source.sha256,
            individual_links__is_active=True,
        )
        .exclude(individual_links__individual=individual)
        .exists()
    ):
        raise ValidationError(
            {"source_file": "Ce même fichier est déjà rattaché à un autre individu."}
        )
    if current_link is not None:
        current_link.is_active = False
        current_link.deactivated_at = timezone.now()
        current_link.save(update_fields=("is_active", "deactivated_at"))
        TargetGenotypeEvidence.objects.filter(
            individual_source=current_link, is_active=True
        ).update(is_active=False, deactivated_at=timezone.now())
    link = IndividualSource(
        organization=organization,
        study=study,
        individual=individual,
        source_file=source,
        assignment_method=IndividualSource.AssignmentMethod.MANUAL,
        confirmed_by=actor,
    )
    link.full_clean()
    link.save()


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
