"""Lectures tenantées des analyses et indicateurs du tableau de bord."""

from django.db.models import Q, QuerySet

from allelefounder.accounts.models import Organization

from .models import AnalysisRun


def analyses_for_organization(
    organization: Organization, *, query: str = "", status: str = ""
) -> QuerySet[AnalysisRun]:
    """Liste les analyses visibles avec des filtres strictement tenantés."""
    runs = AnalysisRun.objects.filter(organization=organization).select_related(
        "study", "snapshot", "initiated_by"
    )
    if query:
        runs = runs.filter(
            Q(study__code__icontains=query) | Q(study__name__icontains=query)
        )
    if status in AnalysisRun.Status.values:
        runs = runs.filter(status=status)
    return runs


def analysis_for_organization(
    organization: Organization, public_id: str
) -> AnalysisRun | None:
    """Charge un run sans jamais résoudre son identifiant globalement."""
    return (
        AnalysisRun.objects.filter(organization=organization, public_id=public_id)
        .select_related("study", "snapshot", "initiated_by")
        .prefetch_related("steps", "attempts")
        .first()
    )


def running_analysis_count(organization: Organization) -> int:
    """Compte uniquement les états qui représentent encore du travail."""
    return AnalysisRun.objects.filter(
        organization=organization,
        status__in=(AnalysisRun.Status.QUEUED, AnalysisRun.Status.RUNNING),
    ).count()


def recent_analyses(organization: Organization) -> QuerySet[AnalysisRun]:
    """Retourne les cinq derniers runs du tenant pour le tableau de bord."""
    return analyses_for_organization(organization)[:5]
