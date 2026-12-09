"""Préparation et approbation des plans d'analyse entièrement résolus."""

from __future__ import annotations

import copy
import hashlib
import json
from collections.abc import Iterable, Mapping

from django.db import transaction
from django.utils import timezone

from allelefounder.accounts.models import AuditEvent, Membership, Organization, User
from allelefounder.snapshots.models import StudySnapshot
from allelefounder.studies.models import Study, TargetVariant

from .catalog import (
    CatalogValidationError,
    resolve_profile_configuration,
    resolve_reference_selection,
)
from .models import (
    AnalysisProfileVersion,
    EngineRelease,
    PlanApproval,
    ReferenceAssetVersion,
    ResolvedAnalysisPlan,
    ResolvedPlanReference,
)


class PlanValidationError(Exception):
    """Erreur sûre empêchant la préparation ou l'approbation d'un plan."""


@transaction.atomic
def prepare_resolved_plan(
    *,
    organization: Organization,
    snapshot: StudySnapshot,
    profile: AnalysisProfileVersion,
    engine_release: EngineRelease,
    reference_assets: Iterable[ReferenceAssetVersion],
    analyst_options: Mapping[str, object],
    actor: User,
) -> ResolvedAnalysisPlan:
    """Résout et empreinte un candidat sans lancer le moteur scientifique."""
    locked_snapshot = (
        StudySnapshot.objects.select_for_update()
        .select_related("study")
        .filter(pk=snapshot.pk, organization=organization)
        .first()
    )
    if locked_snapshot is None:
        raise PlanValidationError("L’instantané n’est pas accessible.")
    if locked_snapshot.status != StudySnapshot.Status.APPROVED:
        raise PlanValidationError("L’instantané doit être approuvé.")
    if locked_snapshot.study_revision != locked_snapshot.study.revision:
        raise PlanValidationError(
            "L’étude a changé depuis cet instantané. Préparez un nouveau gel."
        )
    target = TargetVariant.objects.filter(study=locked_snapshot.study).first()
    if target is None:
        raise PlanValidationError("La cible moléculaire de l’instantané est absente.")
    assets = list(reference_assets)
    if not assets:
        raise PlanValidationError("Sélectionnez au moins une référence publiée.")
    try:
        resolved_configuration = resolve_profile_configuration(
            profile=profile,
            engine_release=engine_release,
            assembly=locked_snapshot.study.assembly,
            trusted_context=_trusted_snapshot_context(locked_snapshot.study, target),
            analyst_options=analyst_options,
        )
        resolved_references = resolve_reference_selection(
            profile=profile,
            engine_release=engine_release,
            assembly=locked_snapshot.study.assembly,
            reference_assets=assets,
        )
    except CatalogValidationError as error:
        raise PlanValidationError(str(error)) from error

    component_digests = _snapshot_component_digests(locked_snapshot)
    pipeline_yaml = _canonical_json(resolved_configuration.document) + "\n"
    plan = ResolvedAnalysisPlan.objects.create(
        organization=organization,
        study=locked_snapshot.study,
        snapshot=locked_snapshot,
        profile=profile,
        engine_release=engine_release,
        assembly=locked_snapshot.study.assembly,
        analyst_options=copy.deepcopy(dict(analyst_options)),
        resolved_configuration=copy.deepcopy(resolved_configuration.document),
        pipeline_yaml=pipeline_yaml,
        reference_manifest=copy.deepcopy(resolved_references.document),
        registry_sha256=component_digests[PlanApproval.Kind.REGISTRY],
        assignments_sha256=component_digests[PlanApproval.Kind.ASSIGNMENTS],
        groups_sha256=component_digests[PlanApproval.Kind.GROUPS],
        configuration_sha256=resolved_configuration.sha256,
        references_sha256=resolved_references.sha256,
        content_sha256="0" * 64,
        status=ResolvedAnalysisPlan.Status.DRAFT,
        created_by=actor,
    )
    for asset in assets:
        ResolvedPlanReference.objects.create(
            plan=plan,
            reference_asset=asset,
            usage=asset.usage,
            content_sha256=asset.content_sha256,
        )
    plan.content_sha256 = _canonical_sha256(_plan_payload(plan))
    plan.status = ResolvedAnalysisPlan.Status.PENDING
    plan.full_clean()
    plan.save(update_fields=("content_sha256", "status"))
    _audit(actor=actor, action="analysis_plan.prepared", plan=plan)
    return plan


@transaction.atomic
def decide_plan_component(
    *,
    organization: Organization,
    plan: ResolvedAnalysisPlan,
    kind: str,
    reviewed_sha256: str,
    verdict: str,
    justification: str,
    actor: User,
) -> PlanApproval:
    """Enregistre une décision immuable sur l'empreinte affichée au relecteur."""
    current = (
        ResolvedAnalysisPlan.objects.select_for_update()
        .select_related("snapshot", "profile", "engine_release", "created_by")
        .filter(pk=plan.pk, organization=organization)
        .first()
    )
    if current is None:
        raise PlanValidationError("Le plan n’est pas accessible.")
    if current.status != ResolvedAnalysisPlan.Status.PENDING:
        raise PlanValidationError("Ce plan n’est plus en attente de revue.")
    if actor.pk == current.created_by_id:
        raise PlanValidationError(
            "La personne ayant préparé le plan ne peut pas l’approuver."
        )
    membership = Membership.objects.filter(
        organization=organization,
        user=actor,
        is_active=True,
        role__in=(Membership.Role.REVIEWER, Membership.Role.ADMIN),
    ).first()
    if membership is None:
        raise PlanValidationError("Seul un relecteur peut approuver ce plan.")
    if kind not in PlanApproval.Kind.values:
        raise PlanValidationError("Le type de décision est inconnu.")
    if verdict not in PlanApproval.Verdict.values:
        raise PlanValidationError("Le verdict est inconnu.")
    expected_digest = _approval_digest(current, kind)
    if reviewed_sha256 != expected_digest:
        raise PlanValidationError(
            "L’empreinte revue ne correspond plus à celle du plan."
        )
    if PlanApproval.objects.filter(plan=current, kind=kind).exists():
        raise PlanValidationError("Cette composante possède déjà une décision.")
    if verdict == PlanApproval.Verdict.REJECTED and not justification.strip():
        raise PlanValidationError("Justifiez le refus de cette composante.")
    if kind == PlanApproval.Kind.PLAN:
        prerequisites = set(
            current.approvals.filter(
                kind__in=(
                    PlanApproval.Kind.REGISTRY,
                    PlanApproval.Kind.ASSIGNMENTS,
                    PlanApproval.Kind.GROUPS,
                ),
                verdict=PlanApproval.Verdict.APPROVED,
            ).values_list("kind", flat=True)
        )
        if prerequisites != {
            PlanApproval.Kind.REGISTRY,
            PlanApproval.Kind.ASSIGNMENTS,
            PlanApproval.Kind.GROUPS,
        }:
            raise PlanValidationError(
                "Approuvez d’abord le registre, les affectations et les groupes."
            )
        if verdict == PlanApproval.Verdict.APPROVED:
            _validate_catalog_contracts(current)
    decision = PlanApproval.objects.create(
        plan=current,
        kind=kind,
        reviewed_sha256=reviewed_sha256,
        verdict=verdict,
        reviewer=actor,
        reviewer_role=membership.role,
        justification=justification.strip(),
    )
    if verdict == PlanApproval.Verdict.REJECTED:
        current.status = ResolvedAnalysisPlan.Status.REJECTED
        current.rejected_at = timezone.now()
        current.save(update_fields=("status", "rejected_at"))
    elif kind == PlanApproval.Kind.PLAN:
        current.status = ResolvedAnalysisPlan.Status.APPROVED
        current.approved_by = actor
        current.approved_at = timezone.now()
        current.full_clean()
        current.save(update_fields=("status", "approved_by", "approved_at"))
    _audit(
        actor=actor,
        action=f"analysis_plan.{kind.lower()}_{verdict.lower()}",
        plan=current,
    )
    return decision


def approval_rows(plan: ResolvedAnalysisPlan) -> list[dict[str, object]]:
    """Présente les quatre décisions et leurs empreintes exactes."""
    indexed = {decision.kind: decision for decision in plan.approvals.all()}
    return [
        {
            "kind": kind,
            "label": label,
            "sha256": _approval_digest(plan, kind),
            "decision": indexed.get(kind),
        }
        for kind, label in PlanApproval.Kind.choices
    ]


def _trusted_snapshot_context(
    study: Study, target: TargetVariant
) -> dict[str, dict[str, object]]:
    return {
        "project": {"project_id": study.code, "assembly": study.assembly},
        "target": {
            "gene": target.gene,
            "chromosome": target.chromosome,
            "position_bp": target.position_bp,
            "ref": target.ref,
            "alt": target.alt,
            "transcript": target.transcript,
            "project_variant_id": target.project_variant_id,
            "rsid": target.rsid or None,
        },
        "inputs": {
            "acpa_samples_dir": "sources",
            "sample_metadata": "samples.tsv",
            "target_variant_metadata": "variant.yaml",
            "target_variant_genotypes": "genotypes.tsv",
            "genetic_map": None,
            "genetic_map_catalog": None,
            "reference_panel_catalog": None,
        },
    }


def _snapshot_component_digests(snapshot: StudySnapshot) -> dict[str, str]:
    artifacts = {artifact.name: artifact for artifact in snapshot.artifacts.all()}
    required = {"samples.tsv", "pipeline.yaml", "snapshot.manifest.json"}
    if required - set(artifacts):
        raise PlanValidationError(
            "L’instantané ne contient pas tous les contrats requis pour le plan."
        )
    assignments = [
        {
            "sample_id": str(source.sample.public_id) if source.sample_id else None,
            "assignment_id": (
                str(source.assignment.public_id) if source.assignment_id else None
            ),
            "source_id": str(source.source_file.public_id),
            "original_sha256": source.sha256,
            "materialized_sha256": source.materialized_sha256,
        }
        for source in snapshot.source_references.select_related(
            "sample", "assignment", "source_file"
        ).order_by("internal_name")
    ]
    return {
        PlanApproval.Kind.REGISTRY: artifacts["samples.tsv"].sha256,
        PlanApproval.Kind.ASSIGNMENTS: _canonical_sha256(assignments),
        PlanApproval.Kind.GROUPS: _canonical_sha256(
            {
                "samples_sha256": artifacts["samples.tsv"].sha256,
                "pipeline_sha256": artifacts["pipeline.yaml"].sha256,
            }
        ),
    }


def _approval_digest(plan: ResolvedAnalysisPlan, kind: str) -> str:
    return {
        PlanApproval.Kind.REGISTRY: plan.registry_sha256,
        PlanApproval.Kind.ASSIGNMENTS: plan.assignments_sha256,
        PlanApproval.Kind.GROUPS: plan.groups_sha256,
        PlanApproval.Kind.PLAN: plan.content_sha256,
    }[kind]


def _validate_catalog_contracts(plan: ResolvedAnalysisPlan) -> None:
    if plan.profile.status != AnalysisProfileVersion.Status.PUBLISHED:
        raise PlanValidationError("Le profil du plan n’est plus publié.")
    if plan.engine_release.status != EngineRelease.Status.QUALIFIED:
        raise PlanValidationError("La release du plan n’est plus qualifiée.")
    if plan.snapshot.status != StudySnapshot.Status.APPROVED:
        raise PlanValidationError("L’instantané du plan n’est plus approuvé.")
    links = list(plan.reference_links.select_related("reference_asset"))
    if any(
        link.reference_asset.status != ReferenceAssetVersion.Status.PUBLISHED
        or link.reference_asset.content_sha256 != link.content_sha256
        for link in links
    ):
        raise PlanValidationError("Une référence du plan n’est plus publiée.")
    try:
        references = resolve_reference_selection(
            profile=plan.profile,
            engine_release=plan.engine_release,
            assembly=plan.assembly,
            reference_assets=[link.reference_asset for link in links],
        )
    except CatalogValidationError as error:
        raise PlanValidationError(str(error)) from error
    if references.sha256 != plan.references_sha256:
        raise PlanValidationError("Les références résolues ne correspondent plus.")


def _plan_payload(plan: ResolvedAnalysisPlan) -> dict[str, object]:
    return {
        "snapshot": {
            "public_id": str(plan.snapshot.public_id),
            "review_digest": plan.snapshot.review_digest,
            "manifest_sha256": plan.snapshot.manifest_sha256,
        },
        "profile_sha256": plan.profile.content_sha256,
        "engine_release_sha256": plan.engine_release.content_sha256,
        "assembly": plan.assembly,
        "analyst_options": plan.analyst_options,
        "component_digests": {
            "registry": plan.registry_sha256,
            "assignments": plan.assignments_sha256,
            "groups": plan.groups_sha256,
            "configuration": plan.configuration_sha256,
            "references": plan.references_sha256,
        },
        "reference_manifest": plan.reference_manifest,
        "pipeline_yaml": plan.pipeline_yaml,
    }


def _canonical_json(document: object) -> str:
    return json.dumps(
        document, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )


def _canonical_sha256(document: object) -> str:
    return hashlib.sha256(_canonical_json(document).encode("utf-8")).hexdigest()


def _audit(*, actor: User, action: str, plan: ResolvedAnalysisPlan) -> None:
    AuditEvent.objects.create(
        organization=plan.organization,
        actor=actor,
        action=action,
        target_type="resolved_analysis_plan",
        target_id=str(plan.public_id),
    )
