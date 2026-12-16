"""Services transactionnels de modification des brouillons d'étude."""

from collections.abc import Iterable, Mapping
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from allelefounder.accounts.models import AuditEvent, Organization, User

from .imports import ControlImportRow
from .models import (
    AnalyticalGroup,
    BiologicalSample,
    Family,
    GroupMembership,
    Individual,
    SampleExternalIdentifier,
    Study,
    StudyAnalysisPreparation,
    StudyBibliographyReference,
    StudyClinicalContext,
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
def save_study_clinical_context(
    *,
    organization: Organization,
    study: Study,
    actor: User,
    expected_revision: int,
    values: Mapping[str, Any],
    selected_reference_ids: Iterable[int],
    validate: bool = False,
) -> StudyClinicalContext:
    """Enregistre ou valide le texte clinique sans lier clinique et génotype."""
    selected_ids = set(selected_reference_ids)
    locked = lock_study_revision(
        organization=organization,
        study=study,
        expected_revision=expected_revision,
    )
    clinical_context = (
        StudyClinicalContext.objects.select_for_update().filter(study=locked).first()
    )
    previous_identity = None
    previous_description = ""
    previous_selected_ids: set[int] = set()
    if clinical_context is not None:
        previous_identity = (
            clinical_context.syndrome_name,
            clinical_context.gene_symbol,
            clinical_context.phenotype_terms,
        )
        previous_selected_ids = set(
            StudyBibliographyReference.objects.filter(
                clinical_context=clinical_context,
                is_selected=True,
            ).values_list("pk", flat=True)
        )
        previous_description = clinical_context.clinical_description
    if clinical_context is None:
        clinical_context = StudyClinicalContext(
            organization=organization,
            study=locked,
            updated_by=actor,
        )
    for field, value in values.items():
        setattr(clinical_context, field, value)
    clinical_context.organization = organization
    clinical_context.updated_by = actor
    clinical_context.status = StudyClinicalContext.Status.DRAFT
    clinical_context.validated_by = None
    clinical_context.validated_at = None
    current_identity = (
        clinical_context.syndrome_name,
        clinical_context.gene_symbol,
        clinical_context.phenotype_terms,
    )
    bibliography_identity_changed = previous_identity is not None and (
        previous_identity[:2] != current_identity[:2]
    )
    synthesis_inputs_changed = previous_identity is not None and (
        previous_identity != current_identity or previous_selected_ids != selected_ids
    )
    if synthesis_inputs_changed:
        clinical_context.synthesis_outline = []
        clinical_context.synthesis_comparative_tables = []
        clinical_context.synthesis_citation_order = []
        clinical_context.synthesis_corpus_sha256 = ""
    if (
        bibliography_identity_changed
        and clinical_context.clinical_description == previous_description
    ):
        clinical_context.clinical_description = ""
    clinical_context.full_clean()
    clinical_context.save()

    if bibliography_identity_changed:
        selected_ids = set()
        StudyBibliographyReference.objects.select_for_update().filter(
            organization=organization,
            study=locked,
            clinical_context=clinical_context,
            is_in_current_corpus=True,
        ).update(
            is_in_current_corpus=False,
            is_selected=False,
            updated_at=timezone.now(),
        )

    references = list(
        StudyBibliographyReference.objects.select_for_update().filter(
            organization=organization,
            study=locked,
            clinical_context=clinical_context,
            is_in_current_corpus=True,
        )
    )
    available_ids = {reference.pk for reference in references}
    if selected_ids - available_ids:
        raise ValidationError(
            {"selected_references": "Une référence sélectionnée est inaccessible."}
        )
    selected_references = [
        reference for reference in references if reference.pk in selected_ids
    ]
    for reference in selected_references:
        if not reference.can_be_cited:
            raise ValidationError(
                {
                    "selected_references": (
                        "Une référence doit être vérifiée, ouverte et non "
                        "rétractée avant sa sélection."
                    )
                }
            )

    for reference in references:
        is_selected = reference.pk in selected_ids
        if reference.is_selected != is_selected:
            reference.is_selected = is_selected
            reference.full_clean()
            reference.save(update_fields=("is_selected", "updated_at"))

    action = "study.clinical_context_updated"
    if validate:
        if not selected_references:
            raise ValidationError(
                {
                    "selected_references": (
                        "Sélectionnez au moins une référence vérifiée avant validation."
                    )
                }
            )
        clinical_context.status = StudyClinicalContext.Status.VALIDATED
        clinical_context.validated_by = actor
        clinical_context.validated_at = timezone.now()
        clinical_context.full_clean()
        clinical_context.save(
            update_fields=("status", "validated_by", "validated_at", "updated_at")
        )
        action = "study.clinical_context_validated"

    advance_study_revision(locked, actor=actor, action=action)
    return clinical_context


@transaction.atomic
def set_bibliography_reference_dismissed(
    *,
    organization: Organization,
    study: Study,
    actor: User,
    reference_public_id: str,
    expected_revision: int,
    dismissed: bool,
) -> StudyBibliographyReference:
    """Retire ou restaure une référence sans effacer sa trace de vérification."""
    locked = lock_study_revision(
        organization=organization,
        study=study,
        expected_revision=expected_revision,
    )
    reference = (
        StudyBibliographyReference.objects.select_for_update()
        .filter(
            organization=organization,
            study=locked,
            public_id=reference_public_id,
            is_in_current_corpus=True,
        )
        .first()
    )
    if reference is None:
        raise ValidationError("Cette référence bibliographique est inaccessible.")
    if reference.is_dismissed == dismissed:
        return reference

    reference.is_dismissed = dismissed
    reference.is_selected = False
    reference.dismissed_by = actor if dismissed else None
    reference.dismissed_at = timezone.now() if dismissed else None
    reference.full_clean()
    reference.save(
        update_fields=(
            "is_dismissed",
            "is_selected",
            "dismissed_by",
            "dismissed_at",
            "updated_at",
        )
    )
    action = (
        "study.bibliography_reference_dismissed"
        if dismissed
        else "study.bibliography_reference_restored"
    )
    advance_study_revision(locked, actor=actor, action=action)
    return reference


@transaction.atomic
def save_analysis_preparation(
    *,
    organization: Organization,
    study: Study,
    actor: User,
    expected_revision: int,
    values: Mapping[str, Any],
) -> StudyAnalysisPreparation:
    """Enregistre un brouillon déclaratif sans publier de tâche scientifique."""
    locked = lock_study_revision(
        organization=organization,
        study=study,
        expected_revision=expected_revision,
    )
    preparation = (
        StudyAnalysisPreparation.objects.select_for_update()
        .filter(study=locked)
        .first()
    )
    if preparation is None:
        preparation = StudyAnalysisPreparation(study=locked, updated_by=actor)
    for field, value in values.items():
        setattr(preparation, field, value)
    preparation.updated_by = actor
    preparation.full_clean()
    preparation.save()
    advance_study_revision(
        locked,
        actor=actor,
        action="study.analysis_preparation_updated",
    )
    return preparation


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


@transaction.atomic
def create_analytical_group(
    *,
    organization: Organization,
    study: Study,
    actor: User,
    expected_revision: int,
    values: Mapping[str, Any],
    samples: Iterable[BiologicalSample] = (),
) -> AnalyticalGroup:
    """Crée la première version en brouillon et ses appartenances explicites."""
    locked = lock_study_revision(
        organization=organization,
        study=study,
        expected_revision=expected_revision,
    )
    group = AnalyticalGroup(
        organization=organization,
        study=locked,
        created_by=actor,
        group_code=str(values["group_code"]).strip().upper(),
        label=values["label"],
        role=values["role"],
    )
    group.full_clean()
    group.save()
    _replace_group_memberships(group=group, actor=actor, samples=samples)
    advance_study_revision(locked, actor=actor, action="study.group_created")
    return group


@transaction.atomic
def update_analytical_group_draft(
    *,
    organization: Organization,
    study: Study,
    group: AnalyticalGroup,
    actor: User,
    expected_revision: int,
    values: Mapping[str, Any],
    samples: Iterable[BiologicalSample],
) -> AnalyticalGroup:
    """Met à jour uniquement une version encore en brouillon."""
    locked_study = lock_study_revision(
        organization=organization,
        study=study,
        expected_revision=expected_revision,
    )
    current = (
        AnalyticalGroup.objects.select_for_update()
        .filter(
            pk=group.pk,
            organization=organization,
            study=locked_study,
        )
        .first()
    )
    if current is None:
        raise ValidationError("Ce groupe n’est pas accessible.")
    if current.status != AnalyticalGroup.Status.DRAFT:
        raise ValidationError("Une version approuvée ne peut plus être modifiée.")
    if "group_code" in values:
        proposed_code = str(values["group_code"]).strip().upper()
        if current.supersedes_id and proposed_code != current.group_code:
            raise ValidationError(
                {"group_code": "Le code reste stable entre les versions."}
            )
        current.group_code = proposed_code
    current.label = values.get("label", current.label)
    current.role = values.get("role", current.role)
    current.full_clean()
    current.save(update_fields=("group_code", "label", "role"))
    _replace_group_memberships(group=current, actor=actor, samples=samples)
    advance_study_revision(
        locked_study, actor=actor, action="study.group_draft_updated"
    )
    return current


@transaction.atomic
def approve_analytical_group(
    *,
    organization: Organization,
    study: Study,
    group: AnalyticalGroup,
    actor: User,
    expected_revision: int,
) -> AnalyticalGroup:
    """Approuve une version et remplace explicitement la version précédente."""
    locked_study = lock_study_revision(
        organization=organization,
        study=study,
        expected_revision=expected_revision,
    )
    current = (
        AnalyticalGroup.objects.select_for_update()
        .filter(
            pk=group.pk,
            organization=organization,
            study=locked_study,
        )
        .first()
    )
    if current is None:
        raise ValidationError("Ce groupe n’est pas accessible.")
    if current.status != AnalyticalGroup.Status.DRAFT:
        raise ValidationError("Seul un groupe en brouillon peut être approuvé.")
    memberships = list(current.memberships.select_related("sample__individual"))
    if not memberships:
        raise ValidationError("Ajoutez au moins un échantillon avant l’approbation.")
    for membership in memberships:
        membership.full_clean()
    previous = (
        AnalyticalGroup.objects.select_for_update()
        .filter(
            study=locked_study,
            group_code=current.group_code,
            status=AnalyticalGroup.Status.APPROVED,
        )
        .exclude(pk=current.pk)
        .first()
    )
    approved_at = timezone.now()
    if previous is not None:
        previous.status = AnalyticalGroup.Status.SUPERSEDED
        previous.superseded_at = approved_at
        previous.save(update_fields=("status", "superseded_at"))
    current.status = AnalyticalGroup.Status.APPROVED
    current.approved_by = actor
    current.approved_at = approved_at
    current.full_clean()
    current.save(update_fields=("status", "approved_by", "approved_at"))
    advance_study_revision(locked_study, actor=actor, action="study.group_approved")
    return current


@transaction.atomic
def create_analytical_group_version(
    *,
    organization: Organization,
    study: Study,
    group: AnalyticalGroup,
    actor: User,
    expected_revision: int,
) -> AnalyticalGroup:
    """Clone une version approuvée dans un nouveau brouillon modifiable."""
    locked_study = lock_study_revision(
        organization=organization,
        study=study,
        expected_revision=expected_revision,
    )
    previous = (
        AnalyticalGroup.objects.select_for_update()
        .filter(
            pk=group.pk,
            organization=organization,
            study=locked_study,
            status=AnalyticalGroup.Status.APPROVED,
        )
        .first()
    )
    if previous is None:
        raise ValidationError("Seule la version approuvée peut être versionnée.")
    if AnalyticalGroup.objects.filter(
        study=locked_study,
        group_code=previous.group_code,
        status=AnalyticalGroup.Status.DRAFT,
    ).exists():
        raise ValidationError("Une nouvelle version est déjà en préparation.")
    latest_version = (
        AnalyticalGroup.objects.filter(
            study=locked_study, group_code=previous.group_code
        ).aggregate(latest=Max("version"))["latest"]
        or previous.version
    )
    current = AnalyticalGroup(
        organization=organization,
        study=locked_study,
        group_code=previous.group_code,
        version=latest_version + 1,
        label=previous.label,
        role=previous.role,
        supersedes=previous,
        created_by=actor,
    )
    current.full_clean()
    current.save()
    cloned_samples = previous.memberships.select_related("sample").values_list(
        "sample_id", flat=True
    )
    samples = BiologicalSample.objects.filter(pk__in=cloned_samples)
    _replace_group_memberships(group=current, actor=actor, samples=samples)
    advance_study_revision(
        locked_study, actor=actor, action="study.group_version_created"
    )
    return current


@transaction.atomic
def import_control_samples(
    *,
    organization: Organization,
    study: Study,
    group: AnalyticalGroup,
    actor: User,
    expected_revision: int,
    rows: Iterable[ControlImportRow],
) -> tuple[BiologicalSample, ...]:
    """Importe des témoins comme familles unitaires dans un groupe brouillon."""
    locked_study = lock_study_revision(
        organization=organization,
        study=study,
        expected_revision=expected_revision,
    )
    current = (
        AnalyticalGroup.objects.select_for_update()
        .filter(
            pk=group.pk,
            organization=organization,
            study=locked_study,
        )
        .first()
    )
    if current is None:
        raise ValidationError("Ce groupe n’est pas accessible.")
    if current.status != AnalyticalGroup.Status.DRAFT:
        raise ValidationError("L’import exige une version en brouillon.")
    if current.role != AnalyticalGroup.Role.INDEPENDENT_CONTROL:
        raise ValidationError("L’import groupé est réservé aux témoins indépendants.")
    parsed_rows = tuple(rows)
    if not parsed_rows:
        raise ValidationError("Le registre ne contient aucun témoin.")
    imported: list[BiologicalSample] = []
    for row in parsed_rows:
        if Family.objects.filter(
            study=locked_study, family_code=row.family_code
        ).exists():
            raise ValidationError(
                f"Le FID {row.family_code} existe déjà dans cette étude."
            )
        family = Family(
            study=locked_study,
            family_code=row.family_code,
            label="Témoin indépendant importé",
        )
        family.full_clean()
        family.save()
        individual = Individual(
            study=locked_study,
            family=family,
            individual_code=row.individual_code,
            sample_id=row.sample_id,
            sex=row.sex,
            clinical_status=Individual.ClinicalStatus.NOT_REPORTED,
            group_label=current.group_code,
        )
        individual.full_clean()
        individual.save()
        sample = ensure_primary_sample(
            organization=organization,
            study=locked_study,
            individual=individual,
        )
        if row.lab_reference:
            record_sample_external_identifier(
                organization=organization,
                study=locked_study,
                sample=sample,
                actor=actor,
                values={
                    "identifier_type": (
                        SampleExternalIdentifier.IdentifierType.LAB_SAMPLE
                    ),
                    "issuer": row.lab_issuer,
                    "value": row.lab_reference,
                },
            )
        membership = GroupMembership(
            organization=organization,
            study=locked_study,
            group=current,
            sample=sample,
            added_by=actor,
        )
        membership.full_clean()
        membership.save()
        imported.append(sample)
    advance_study_revision(
        locked_study, actor=actor, action="study.control_samples_imported"
    )
    return tuple(imported)


def _replace_group_memberships(
    *,
    group: AnalyticalGroup,
    actor: User,
    samples: Iterable[BiologicalSample],
) -> None:
    """Remplace atomiquement les membres d'un brouillon après validation tenantée."""
    if group.status != AnalyticalGroup.Status.DRAFT:
        raise ValidationError("Les membres d’une version approuvée sont immuables.")
    selected = list(samples)
    if len({sample.pk for sample in selected}) != len(selected):
        raise ValidationError("Un échantillon ne peut apparaître qu’une fois.")
    memberships = [
        GroupMembership(
            organization=group.organization,
            study=group.study,
            group=group,
            sample=sample,
            added_by=actor,
        )
        for sample in selected
    ]
    for membership in memberships:
        membership.full_clean()
    group.memberships.all().delete()
    GroupMembership.objects.bulk_create(memberships)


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
