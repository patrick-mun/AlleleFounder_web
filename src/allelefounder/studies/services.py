"""Services transactionnels de modification des brouillons d'étude."""

from collections.abc import Mapping
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction

from allelefounder.accounts.models import AuditEvent, Organization, User

from .models import (
    BiologicalSample,
    Family,
    Individual,
    SampleExternalIdentifier,
    Study,
    StudyRevisionEvent,
    TargetVariant,
)


class StudyRevisionConflict(Exception):
    """Signale qu'un autre utilisateur a modifié le brouillon."""


@transaction.atomic
def create_study(
    *, organization: Organization, actor: User, values: Mapping[str, Any]
) -> Study:
    """Crée la première révision d'un brouillon tenanté."""
    study = Study(organization=organization, created_by=actor, **values)
    study.full_clean()
    study.save()
    _record_revision(study=study, actor=actor, action="study.created")
    return study


@transaction.atomic
def update_study_context(
    *,
    organization: Organization,
    study: Study,
    actor: User,
    expected_revision: int,
    values: Mapping[str, Any],
) -> Study:
    """Met à jour le contexte en contrôlant la révision du navigateur."""
    locked = lock_study_revision(
        organization=organization,
        study=study,
        expected_revision=expected_revision,
    )
    for field, value in values.items():
        setattr(locked, field, value)
    locked.full_clean()
    advance_study_revision(
        locked,
        actor=actor,
        action="study.context_updated",
        save_all_fields=True,
    )
    return locked


@transaction.atomic
def save_target_variant(
    *,
    organization: Organization,
    study: Study,
    actor: User,
    expected_revision: int,
    values: Mapping[str, Any],
) -> TargetVariant:
    """Crée ou remplace la définition structurée de la cible."""
    locked = lock_study_revision(
        organization=organization,
        study=study,
        expected_revision=expected_revision,
    )
    target = TargetVariant.objects.select_for_update().filter(study=locked).first()
    if target is None:
        target = TargetVariant(study=locked, assembly=locked.assembly)
    for field, value in values.items():
        setattr(target, field, value)
    target.assembly = locked.assembly
    target.full_clean()
    target.save()
    advance_study_revision(locked, actor=actor, action="study.target_updated")
    return target


@transaction.atomic
def create_family(
    *,
    organization: Organization,
    study: Study,
    actor: User,
    expected_revision: int,
    values: Mapping[str, Any],
) -> Family:
    """Ajoute une famille au brouillon courant."""
    locked = lock_study_revision(
        organization=organization,
        study=study,
        expected_revision=expected_revision,
    )
    family = Family(study=locked, **values)
    family.full_clean()
    family.save()
    advance_study_revision(locked, actor=actor, action="study.family_added")
    return family


@transaction.atomic
def delete_empty_family(
    *,
    organization: Organization,
    study: Study,
    family: Family,
    actor: User,
    expected_revision: int,
) -> None:
    """Supprime une famille vide sans cascader vers des données métier."""
    locked = lock_study_revision(
        organization=organization,
        study=study,
        expected_revision=expected_revision,
    )
    current = (
        Family.objects.select_for_update().filter(pk=family.pk, study=locked).first()
    )
    if current is None:
        raise ValidationError("La famille n’appartient pas à cette étude.")
    if current.individuals.exists():
        raise ValidationError(
            "Cette famille contient des individus et ne peut pas être "
            "supprimée en bloc."
        )
    current.delete()
    advance_study_revision(locked, actor=actor, action="study.family_deleted")


@transaction.atomic
def create_individual(
    *,
    organization: Organization,
    study: Study,
    family: Family,
    actor: User,
    expected_revision: int,
    values: Mapping[str, Any],
) -> Individual:
    """Ajoute un individu sans donnée génétique."""
    locked = lock_study_revision(
        organization=organization,
        study=study,
        expected_revision=expected_revision,
    )
    locked_family = (
        Family.objects.select_for_update().filter(pk=family.pk, study=locked).first()
    )
    if locked_family is None:
        raise ValidationError("La famille n’appartient pas à cette étude.")
    individual = Individual(study=locked, family=locked_family, **values)
    individual.full_clean()
    individual.save()
    ensure_primary_sample(
        organization=organization,
        study=locked,
        individual=individual,
    )
    advance_study_revision(locked, actor=actor, action="study.individual_added")
    return individual


@transaction.atomic
def update_individual(
    *,
    organization: Organization,
    study: Study,
    family: Family,
    individual: Individual,
    actor: User,
    expected_revision: int,
    values: Mapping[str, Any],
) -> Individual:
    """Modifie un individu existant avec contrôle des liens familiaux."""
    locked = lock_study_revision(
        organization=organization,
        study=study,
        expected_revision=expected_revision,
    )
    current = (
        Individual.objects.select_for_update()
        .filter(
            pk=individual.pk,
            family=family,
            study=locked,
        )
        .first()
    )
    if current is None:
        raise ValidationError("L’individu n’appartient pas à cette famille.")
    for field, value in values.items():
        setattr(current, field, value)
    current.full_clean()
    current.save()
    ensure_primary_sample(
        organization=organization,
        study=locked,
        individual=current,
    )
    advance_study_revision(locked, actor=actor, action="study.individual_updated")
    return current


@transaction.atomic
def ensure_primary_sample(
    *, organization: Organization, study: Study, individual: Individual
) -> BiologicalSample:
    """Crée ou synchronise l'échantillon principal compatible avec l'ancien contrat."""
    sample = (
        BiologicalSample.objects.select_for_update()
        .filter(individual=individual, is_primary=True, is_active=True)
        .first()
    )
    if sample is None:
        sample = BiologicalSample(
            organization=organization,
            study=study,
            individual=individual,
            sample_id=individual.sample_id,
        )
    else:
        sample.organization = organization
        sample.study = study
        sample.sample_id = individual.sample_id
    sample.full_clean()
    sample.save()
    return sample


@transaction.atomic
def record_sample_external_identifier(
    *,
    organization: Organization,
    study: Study,
    sample: BiologicalSample,
    actor: User,
    values: Mapping[str, Any] | None,
) -> SampleExternalIdentifier | None:
    """Enregistre une référence externe facultative sans exposer sa valeur à l'audit."""
    if not values:
        return None
    identifier_type = str(values["identifier_type"])
    issuer = str(values["issuer"]).strip()
    value = str(values["value"]).strip()
    existing = SampleExternalIdentifier.objects.select_for_update().filter(
        study=study,
        identifier_type=identifier_type,
        issuer=issuer,
        value=value,
        is_active=True,
    )
    identifier = existing.first()
    if identifier is not None:
        if identifier.sample_id == sample.pk:
            return identifier
        raise ValidationError(
            {
                "external_identifier_value": (
                    "Cette référence externe active est déjà attribuée à un "
                    "autre échantillon de l’étude."
                )
            }
        )
    identifier = SampleExternalIdentifier(
        organization=organization,
        study=study,
        sample=sample,
        recorded_by=actor,
        identifier_type=identifier_type,
        issuer=issuer,
        value=value,
    )
    identifier.full_clean()
    identifier.save()
    return identifier


def lock_study_revision(
    *, organization: Organization, study: Study, expected_revision: int
) -> Study:
    locked = (
        Study.objects.select_for_update()
        .filter(pk=study.pk, organization=organization)
        .first()
    )
    if locked is None:
        raise ValidationError("Cette étude n’est pas accessible.")
    if locked.revision != expected_revision:
        raise StudyRevisionConflict
    return locked


def advance_study_revision(
    study: Study, *, actor: User, action: str, save_all_fields: bool = False
) -> None:
    study.revision += 1
    if save_all_fields:
        study.save()
    else:
        study.save(update_fields=("revision", "updated_at"))
    _record_revision(study=study, actor=actor, action=action)


def _record_revision(*, study: Study, actor: User, action: str) -> None:
    StudyRevisionEvent.objects.create(
        study=study,
        revision=study.revision,
        actor=actor,
        action=action,
    )
    AuditEvent.objects.create(
        organization=study.organization,
        actor=actor,
        action=action,
        target_type="study",
        target_id=str(study.public_id),
    )
