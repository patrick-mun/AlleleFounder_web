"""Lectures tenantées du domaine des études."""

from django.db.models import Prefetch, Q, QuerySet

from allelefounder.accounts.models import Organization

from .models import Family, Individual, Study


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
