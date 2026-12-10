"""Lectures tenantées du domaine des études."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from django.db.models import Prefetch, Q, QuerySet

from allelefounder.accounts.models import Organization

from .models import AnalyticalGroup, Family, Individual, Study


@dataclass(frozen=True)
class StudyProgressStep:
    """État observable d'une étape de préparation, sans inférence scientifique."""

    number: int
    label: str
    route_name: str
    state: Literal["complete", "current", "pending"]


@dataclass(frozen=True)
class StudyProgress:
    """Synthèse administrative des huit étapes persistées d'une étude."""

    study: Study
    steps: tuple[StudyProgressStep, ...]
    completed_steps: int
    current_step_label: str
    next_action_label: str
    next_route_name: str
    has_approved_snapshot: bool


def study_progress_for_organization(
    organization: Organization,
) -> tuple[StudyProgress, ...]:
    """Calcule un avancement factuel pour les études de l'organisation active."""
    studies = studies_for_organization(organization).select_related("target_variant")
    return tuple(_study_progress(study) for study in studies)


def _study_progress(study: Study) -> StudyProgress:
    """Évalue les données persistées qui matérialisent chaque étape du parcours."""
    from allelefounder.evidence.models import (
        SampleSourceAssignment,
        SourceFile,
        TargetGenotypeEvidence,
    )
    from allelefounder.snapshots.models import StudySnapshot

    individual_count = study.individuals.count()
    try:
        target_is_ready = study.target_variant.is_validation_complete
    except Study.target_variant.RelatedObjectDoesNotExist:
        target_is_ready = False

    approved_group_exists = study.analytical_groups.filter(
        status=AnalyticalGroup.Status.APPROVED
    ).exists()
    usable_source_count = (
        SampleSourceAssignment.objects.filter(
            study=study,
            status=SampleSourceAssignment.Status.CONFIRMED,
            is_active=True,
            sample__is_active=True,
            sample__is_primary=True,
            source_file__status=SourceFile.Status.VALIDATED,
            source_file__qualification_status=(
                SourceFile.QualificationStatus.ACCEPTED_FOR_SNAPSHOT
            ),
        )
        .values("sample__individual_id")
        .distinct()
        .count()
    )
    genotype_count = (
        TargetGenotypeEvidence.objects.filter(study=study, is_active=True)
        .values("individual_id")
        .distinct()
        .count()
    )
    snapshots = StudySnapshot.objects.filter(
        study=study,
        study_revision=study.revision,
    )
    has_candidate = snapshots.exists()
    has_approved_snapshot = snapshots.filter(
        status=StudySnapshot.Status.APPROVED
    ).exists()

    definitions = (
        ("Contexte", "studies:context", True),
        ("Cible", "studies:target", target_is_ready),
        ("Familles", "studies:families", individual_count > 0),
        ("Groupes", "studies:groups", approved_group_exists),
        (
            "Sources",
            "evidence:sources",
            individual_count > 0 and usable_source_count == individual_count,
        ),
        (
            "Génotypes",
            "evidence:genotypes",
            individual_count > 0 and genotype_count == individual_count,
        ),
        ("Vérification", "snapshots:review", has_candidate),
        ("Gel", "snapshots:freeze", has_approved_snapshot),
    )
    current_index = next(
        (index for index, definition in enumerate(definitions) if not definition[2]),
        None,
    )
    steps = tuple(
        StudyProgressStep(
            number=index + 1,
            label=label,
            route_name=route_name,
            state=(
                "complete"
                if is_complete
                else "current"
                if index == current_index
                else "pending"
            ),
        )
        for index, (label, route_name, is_complete) in enumerate(definitions)
    )
    completed_steps = sum(definition[2] for definition in definitions)
    if current_index is None:
        current_step_label = "Parcours documenté"
        next_action_label = "Consulter l'étude"
        next_route_name = "studies:detail"
    else:
        current_step = steps[current_index]
        current_step_label = current_step.label
        next_action_label = f"Poursuivre : {current_step.label.lower()}"
        next_route_name = current_step.route_name
    return StudyProgress(
        study=study,
        steps=steps,
        completed_steps=completed_steps,
        current_step_label=current_step_label,
        next_action_label=next_action_label,
        next_route_name=next_route_name,
        has_approved_snapshot=has_approved_snapshot,
    )


def studies_for_organization(
    organization: Organization, *, search: str = "", status: str = ""
) -> QuerySet[Study]:
    """Liste les études visibles sans accepter d'organisation du navigateur."""
    studies = Study.objects.filter(organization=organization).select_related(
        "created_by"
    )
    if search:
        studies = studies.filter(Q(code__icontains=search) | Q(name__icontains=search))
    if status in Study.Status.values:
        studies = studies.filter(status=status)
    return studies


def study_for_organization(organization: Organization, public_id: str) -> Study | None:
    """Charge une étude et ses données uniquement dans l'organisation active."""
    individuals = Individual.objects.select_related(
        "father", "mother"
    ).prefetch_related("biological_samples__external_identifiers")
    families = Family.objects.prefetch_related(
        Prefetch("individuals", queryset=individuals)
    )
    return (
        Study.objects.filter(organization=organization, public_id=public_id)
        .select_related("created_by")
        .prefetch_related(Prefetch("families", queryset=families))
        .first()
    )


def family_for_study(study: Study, public_id: str) -> Family | None:
    """Charge une famille dans le périmètre de l'étude déjà tenantée."""
    return Family.objects.filter(study=study, public_id=public_id).first()


def individual_for_family(family: Family, public_id: str) -> Individual | None:
    """Charge un individu dans sa famille, sans résolution globale."""
    return (
        Individual.objects.filter(family=family, public_id=public_id)
        .prefetch_related("biological_samples__external_identifiers")
        .first()
    )


def analytical_groups_for_study(study: Study) -> QuerySet[AnalyticalGroup]:
    """Liste toutes les versions du registre avec leurs membres tenantés."""
    return (
        AnalyticalGroup.objects.filter(study=study, organization=study.organization)
        .select_related("created_by", "approved_by", "supersedes")
        .prefetch_related(
            "memberships__sample__individual__family",
        )
        .order_by("group_code", "-version")
    )


def analytical_group_for_study(study: Study, public_id: str) -> AnalyticalGroup | None:
    """Charge une version uniquement dans l'étude déjà résolue côté serveur."""
    return AnalyticalGroup.objects.filter(
        study=study,
        organization=study.organization,
        public_id=public_id,
    ).first()


def control_group_labels(study: Study) -> tuple[str, ...]:
    """Produit les GROUP_LABEL témoins depuis les seules versions approuvées."""
    return tuple(
        AnalyticalGroup.objects.filter(
            study=study,
            organization=study.organization,
            status=AnalyticalGroup.Status.APPROVED,
            role=AnalyticalGroup.Role.INDEPENDENT_CONTROL,
        )
        .order_by("group_code")
        .values_list("group_code", flat=True)
    )
