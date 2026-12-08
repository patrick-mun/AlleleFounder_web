"""Lectures tenantées des instantanés d'étude."""

from django.db.models import QuerySet

from allelefounder.accounts.models import Organization
from allelefounder.studies.models import Study

from .models import StudySnapshot


def snapshots_for_organization(
    organization: Organization,
) -> QuerySet[StudySnapshot]:
    """Liste les instantanés visibles dans l'organisation active."""
    return StudySnapshot.objects.filter(organization=organization).select_related(
        "study", "created_by", "approved_by"
    )


def snapshots_for_study(study: Study) -> QuerySet[StudySnapshot]:
    """Liste les versions d'une étude déjà tenantée."""
    return StudySnapshot.objects.filter(study=study).select_related(
        "created_by", "approved_by"
    )


def snapshot_for_organization(
    organization: Organization, public_id: str
) -> StudySnapshot | None:
    """Charge un instantané sans résolution globale de son identifiant."""
    return (
        StudySnapshot.objects.filter(organization=organization, public_id=public_id)
        .select_related("study", "created_by", "approved_by")
        .prefetch_related("artifacts", "source_references__individual__family")
        .first()
    )
