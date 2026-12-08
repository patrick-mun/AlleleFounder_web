"""Lectures tenantées des sources et preuves de génotype."""

from django.db.models import Prefetch, QuerySet

from allelefounder.accounts.models import Organization
from allelefounder.studies.models import Individual, Study

from .models import IndividualSource, SourceFile, TargetGenotypeEvidence


def sources_for_study(study: Study) -> QuerySet[SourceFile]:
    return study.source_files.select_related(
        "suggested_individual", "suggested_individual__family", "uploaded_by"
    ).prefetch_related(
        Prefetch(
            "individual_links",
            queryset=IndividualSource.objects.filter(is_active=True).select_related(
                "individual__family"
            ),
            to_attr="active_links",
        )
    )


def source_for_study(study: Study, public_id: str) -> SourceFile | None:
    return SourceFile.objects.filter(study=study, public_id=public_id).first()


def source_link_for_study(study: Study, public_id: str) -> IndividualSource | None:
    return IndividualSource.objects.filter(study=study, public_id=public_id).first()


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
