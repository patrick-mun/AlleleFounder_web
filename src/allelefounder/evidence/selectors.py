"""Lectures tenantées des sources et preuves de génotype."""

from django.db.models import Prefetch, QuerySet

from allelefounder.accounts.models import Organization
from allelefounder.studies.models import Individual, Study

from .models import (
    IndividualSource,
    SampleSourceAssignment,
    SourceFile,
    SourceQualificationEvent,
    TargetGenotypeEvidence,
)


def sources_for_study(study: Study) -> QuerySet[SourceFile]:
    return study.source_files.select_related(
        "suggested_individual", "suggested_individual__family", "registered_by"
    ).prefetch_related(
        Prefetch(
            "individual_links",
            queryset=IndividualSource.objects.filter(is_active=True).select_related(
                "individual__family"
            ),
            to_attr="active_links",
        )
    )


def source_link_for_study(study: Study, public_id: str) -> IndividualSource | None:
    return IndividualSource.objects.filter(study=study, public_id=public_id).first()


def assignments_for_study(study: Study) -> QuerySet[SampleSourceAssignment]:
    return (
        SampleSourceAssignment.objects.filter(study=study)
        .select_related(
            "source_file",
            "sample__individual__family",
            "matched_external_identifier",
            "proposed_by",
            "confirmed_by",
            "deactivated_by",
        )
        .prefetch_related(
            Prefetch(
                "source_file__qualification_events",
                queryset=SourceQualificationEvent.objects.select_related("actor"),
                to_attr="qualification_history",
            )
        )
        .order_by("-is_active", "source_file__original_name", "proposed_at")
    )


def assignment_for_study(study: Study, public_id: str) -> SampleSourceAssignment | None:
    return (
        SampleSourceAssignment.objects.filter(study=study, public_id=public_id)
        .select_related("source_file", "sample__individual")
        .first()
    )


def individuals_with_evidence(study: Study) -> QuerySet[Individual]:
    return study.individuals.select_related("family").prefetch_related(
        Prefetch(
            "source_links",
            queryset=IndividualSource.objects.filter(is_active=True).select_related(
                "source_file"
            ),
            to_attr="active_source_links",
        ),
        Prefetch(
            "genotype_evidence",
            queryset=TargetGenotypeEvidence.objects.filter(is_active=True),
            to_attr="active_genotype_evidence",
        ),
    )


def individual_for_evidence(
    organization: Organization, study: Study, public_id: str
) -> Individual | None:
    return (
        Individual.objects.filter(
            study=study, study__organization=organization, public_id=public_id
        )
        .select_related("family", "study__target_variant")
        .prefetch_related("source_links__source_file", "genotype_evidence")
        .first()
    )


def active_source_for_individual(individual: Individual) -> IndividualSource | None:
    return (
        IndividualSource.objects.filter(individual=individual, is_active=True)
        .select_related("source_file")
        .first()
    )


def active_evidence_for_individual(
    individual: Individual,
) -> TargetGenotypeEvidence | None:
    return TargetGenotypeEvidence.objects.filter(
        individual=individual, is_active=True
    ).first()
