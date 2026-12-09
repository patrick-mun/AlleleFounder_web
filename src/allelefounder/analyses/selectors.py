"""Lectures tenantées des analyses et indicateurs du tableau de bord."""

from django.db.models import Prefetch, Q, QuerySet

from allelefounder.accounts.models import Organization

from .models import (
    AnalysisProfileVersion,
    AnalysisRun,
    EngineRelease,
    ProfileEngineCompatibility,
    ReferenceAssetCompatibility,
    ReferenceAssetVersion,
    ResolvedAnalysisPlan,
)


def published_analysis_profiles() -> QuerySet[AnalysisProfileVersion]:
    """Retourne les profils encore proposés pour de nouveaux plans."""
    return AnalysisProfileVersion.objects.filter(
        status=AnalysisProfileVersion.Status.PUBLISHED
    ).prefetch_related("engine_compatibilities__engine_release")


def qualified_engine_releases() -> QuerySet[EngineRelease]:
    """Retourne les releases encore qualifiées pour de nouveaux plans."""
    current_compatibilities = ProfileEngineCompatibility.objects.filter(
        profile__status=AnalysisProfileVersion.Status.PUBLISHED
    ).select_related("profile")
    return (
        EngineRelease.objects.filter(
            status=EngineRelease.Status.QUALIFIED,
            profile_compatibilities__profile__status=(
                AnalysisProfileVersion.Status.PUBLISHED
            ),
        )
        .distinct()
        .prefetch_related(
            Prefetch(
                "profile_compatibilities",
                queryset=current_compatibilities,
                to_attr="current_profile_compatibilities",
            )
        )
    )


def published_reference_assets() -> QuerySet[ReferenceAssetVersion]:
    """Retourne les références ayant encore une compatibilité exploitable."""
    current_compatibilities = ReferenceAssetCompatibility.objects.filter(
        profile_engine_compatibility__profile__status=(
            AnalysisProfileVersion.Status.PUBLISHED
        ),
        profile_engine_compatibility__engine_release__status=(
            EngineRelease.Status.QUALIFIED
        ),
    ).select_related(
        "profile_engine_compatibility__profile",
        "profile_engine_compatibility__engine_release",
    )
    return (
        ReferenceAssetVersion.objects.filter(
            status=ReferenceAssetVersion.Status.PUBLISHED,
            compatibilities__in=current_compatibilities,
        )
        .distinct()
        .prefetch_related(
            Prefetch(
                "compatibilities",
                queryset=current_compatibilities,
                to_attr="current_compatibilities",
            )
        )
    )


def compatible_reference_assets(
    *,
    profile: AnalysisProfileVersion,
    engine_release: EngineRelease,
    assembly: str,
) -> QuerySet[ReferenceAssetVersion]:
    """Borne la proposition au triplet exact choisi par l'analyste."""
    return ReferenceAssetVersion.objects.filter(
        status=ReferenceAssetVersion.Status.PUBLISHED,
        assembly=assembly,
        compatibilities__profile_engine_compatibility__profile=profile,
        compatibilities__profile_engine_compatibility__engine_release=engine_release,
        compatibilities__profile_engine_compatibility__assembly=assembly,
        compatibilities__profile_engine_compatibility__profile__status=(
            AnalysisProfileVersion.Status.PUBLISHED
        ),
        compatibilities__profile_engine_compatibility__engine_release__status=(
            EngineRelease.Status.QUALIFIED
        ),
    ).distinct()


def analyses_for_organization(
    organization: Organization, *, query: str = "", status: str = ""
) -> QuerySet[AnalysisRun]:
    """Liste les analyses visibles avec des filtres strictement tenantés."""
    runs = AnalysisRun.objects.filter(organization=organization).select_related(
        "study", "snapshot", "resolved_plan", "initiated_by"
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
        .select_related("study", "snapshot", "resolved_plan", "initiated_by")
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


def resolved_plans_for_organization(
    organization: Organization,
) -> QuerySet[ResolvedAnalysisPlan]:
    """Liste les plans du tenant sans exposer ceux d'une autre organisation."""
    return ResolvedAnalysisPlan.objects.filter(
        organization=organization
    ).select_related(
        "study", "snapshot", "profile", "engine_release", "created_by", "approved_by"
    )


def resolved_plan_for_organization(
    organization: Organization, public_id: str
) -> ResolvedAnalysisPlan | None:
    return (
        resolved_plans_for_organization(organization)
        .filter(public_id=public_id)
        .prefetch_related(
            "approvals__reviewer",
            "reference_links__reference_asset",
        )
        .first()
    )
