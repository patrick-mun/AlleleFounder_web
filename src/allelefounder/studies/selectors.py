"""Lectures tenantées du domaine des études."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from django.db.models import Prefetch, Q, QuerySet

from allelefounder.accounts.models import Organization

from .analysis_preparation import (
    PreparationSection,
    RequirementLevel,
    section_requirements_for_analyses,
)
from .models import (
    AnalyticalGroup,
    Family,
    Individual,
    Study,
    StudyAnalysisPreparation,
)


@dataclass(frozen=True)
class StudyProgressStep:
    """État observable d'une étape de préparation, sans inférence scientifique."""

    number: int
    label: str
    route_name: str
    state: Literal["complete", "current", "pending"]


@dataclass(frozen=True)
class StudyWorkflowStep:
    """État factuel et destination d'une action de préparation."""

    number: int
    label: str
    route_name: str
    state: Literal["entered", "validated", "in_progress", "empty"]
    status_label: str
    is_current: bool
    preparation_section: PreparationSection | None
    requirement_level: RequirementLevel | None

    @property
    def is_disabled(self) -> bool:
        """Indique qu’une section n’est pas utile aux analyses retenues."""
        return self.requirement_level == RequirementLevel.NOT_REQUIRED

    @property
    def displayed_status_label(self) -> str:
        """Conserve l’avancement sauf lorsqu’un besoin doit être signalé."""
        if self.requirement_level == RequirementLevel.OPTIONAL:
            return "Facultatif"
        if self.requirement_level == RequirementLevel.NOT_REQUIRED:
            return "Non requis"
        return self.status_label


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


@dataclass(frozen=True)
class _StudyWorkflowFacts:
    """Mesures partagées entre le tableau de bord et les pages d'étude."""

    has_target: bool
    target_is_ready: bool
    family_count: int
    individual_count: int
    group_count: int
    approved_group_count: int
    active_assignment_count: int
    usable_source_count: int
    genotype_count: int
    confirmed_genotype_count: int
    has_candidate: bool
    has_approved_snapshot: bool


WORKFLOW_STATUS_LABELS = {
    "entered": "Renseigné",
    "validated": "Validé",
    "in_progress": "En cours",
    "empty": "Non renseigné",
}


def study_progress_for_organization(
    organization: Organization,
) -> tuple[StudyProgress, ...]:
    """Calcule un avancement factuel pour les études de l'organisation active."""
    studies = studies_for_organization(organization).select_related("target_variant")
    return tuple(_study_progress(study) for study in studies)


def study_workflow_steps(
    study: Study, *, current_route_name: str = ""
) -> tuple[StudyWorkflowStep, ...]:
    """Décrit les huit actions sans confondre présence et validation."""
    facts = _study_workflow_facts(study)
    all_sources_are_usable = (
        facts.individual_count > 0
        and facts.usable_source_count == facts.individual_count
    )
    all_genotypes_are_entered = (
        facts.individual_count > 0 and facts.genotype_count == facts.individual_count
    )
    all_genotypes_are_confirmed = (
        all_genotypes_are_entered
        and facts.confirmed_genotype_count == facts.individual_count
    )
    prerequisites_are_ready = (
        facts.target_is_ready
        and facts.individual_count > 0
        and facts.approved_group_count > 0
        and all_sources_are_usable
        and all_genotypes_are_entered
    )
    selected_analyses = (
        StudyAnalysisPreparation.objects.filter(study=study)
        .values_list("selected_analyses", flat=True)
        .first()
        or []
    )
    section_requirements = (
        {
            requirement.section: requirement.level
            for requirement in section_requirements_for_analyses(selected_analyses)
        }
        if selected_analyses
        else {}
    )
    definitions = (
        ("Contexte", "studies:context", "entered", None),
        (
            "Cible",
            "studies:target",
            "validated"
            if facts.target_is_ready
            else "in_progress"
            if facts.has_target
            else "empty",
            PreparationSection.TARGET,
        ),
        (
            "Familles",
            "studies:families",
            "entered"
            if facts.individual_count > 0
            else "in_progress"
            if facts.family_count > 0
            else "empty",
            PreparationSection.FAMILIES,
        ),
        (
            "Groupes",
            "studies:groups",
            "validated"
            if facts.approved_group_count > 0
            else "in_progress"
            if facts.group_count > 0
            else "empty",
            PreparationSection.GROUPS,
        ),
        (
            "Sources",
            "evidence:sources",
            "validated"
            if all_sources_are_usable
            else "in_progress"
            if facts.active_assignment_count > 0
            else "empty",
            PreparationSection.SOURCES,
        ),
        (
            "Génotypes",
            "evidence:genotypes",
            "validated"
            if all_genotypes_are_confirmed
            else "entered"
            if all_genotypes_are_entered
            else "in_progress"
            if facts.genotype_count > 0
            else "empty",
            PreparationSection.GENOTYPES,
        ),
        (
            "Vérification",
            "snapshots:review",
            "entered"
            if facts.has_candidate
            else "in_progress"
            if prerequisites_are_ready
            else "empty",
            None,
        ),
        (
            "Gel",
            "snapshots:freeze",
            "validated"
            if facts.has_approved_snapshot
            else "in_progress"
            if facts.has_candidate
            else "empty",
            None,
        ),
    )
    return tuple(
        StudyWorkflowStep(
            number=index + 1,
            label=label,
            route_name=route_name,
            state=state,
            status_label=WORKFLOW_STATUS_LABELS[state],
            is_current=route_name == current_route_name,
            preparation_section=preparation_section,
            requirement_level=section_requirements.get(preparation_section),
        )
        for index, (label, route_name, state, preparation_section) in enumerate(
            definitions
        )
    )


def _study_progress(study: Study) -> StudyProgress:
    """Évalue les données persistées qui matérialisent chaque étape du parcours."""
    facts = _study_workflow_facts(study)
    definitions = (
        ("Contexte", "studies:context", True),
        ("Cible", "studies:target", facts.target_is_ready),
        ("Familles", "studies:families", facts.individual_count > 0),
        ("Groupes", "studies:groups", facts.approved_group_count > 0),
        (
            "Sources",
            "evidence:sources",
            facts.individual_count > 0
            and facts.usable_source_count == facts.individual_count,
        ),
        (
            "Génotypes",
            "evidence:genotypes",
            facts.individual_count > 0
            and facts.genotype_count == facts.individual_count,
        ),
        ("Vérification", "snapshots:review", facts.has_candidate),
        ("Gel", "snapshots:freeze", facts.has_approved_snapshot),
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
        has_approved_snapshot=facts.has_approved_snapshot,
    )


def _study_workflow_facts(study: Study) -> _StudyWorkflowFacts:
    """Lit une seule définition des faits persistés du parcours."""
    from allelefounder.evidence.models import (
        SampleSourceAssignment,
        SourceFile,
        TargetGenotypeEvidence,
    )
    from allelefounder.snapshots.models import StudySnapshot

    family_count = study.families.count()
    individual_count = study.individuals.count()
    try:
        has_target = True
        target_is_ready = study.target_variant.is_validation_complete
    except Study.target_variant.RelatedObjectDoesNotExist:
        has_target = False
        target_is_ready = False

    group_count = study.analytical_groups.count()
    approved_group_count = study.analytical_groups.filter(
        status=AnalyticalGroup.Status.APPROVED
    ).count()
    active_assignment_count = SampleSourceAssignment.objects.filter(
        study=study,
        is_active=True,
    ).count()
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
    confirmed_genotype_count = (
        TargetGenotypeEvidence.objects.filter(
            study=study,
            is_active=True,
            verification_status=TargetGenotypeEvidence.VerificationStatus.CONFIRMED,
        )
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

    return _StudyWorkflowFacts(
        has_target=has_target,
        target_is_ready=target_is_ready,
        family_count=family_count,
        individual_count=individual_count,
        group_count=group_count,
        approved_group_count=approved_group_count,
        active_assignment_count=active_assignment_count,
        usable_source_count=usable_source_count,
        genotype_count=genotype_count,
        confirmed_genotype_count=confirmed_genotype_count,
        has_candidate=has_candidate,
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
