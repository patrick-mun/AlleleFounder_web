"""Services transactionnels de préparation et d'approbation des instantanés."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from allelefounder.accounts.models import AuditEvent, Organization, User
from allelefounder.evidence.models import IndividualSource, SampleSourceAssignment
from allelefounder.evidence.qualification import (
    QUALIFICATION_VERSION,
    SourceQualificationFailure,
    verify_accepted_materialization,
)
from allelefounder.studies.models import Study

from .compiler import (
    COMPILER_VERSION,
    CONTRACT_VERSION,
    CompiledSource,
    compile_study_inputs,
)
from .models import SnapshotArtifact, SnapshotSource, StudySnapshot
from .storage import SnapshotStorageError, get_snapshot_storage

CONTENT_TYPES = {
    "samples.tsv": "text/tab-separated-values",
    "variant.yaml": "application/yaml",
    "genotypes.tsv": "text/tab-separated-values",
    "pipeline.yaml": "application/yaml",
    "snapshot.manifest.json": "application/json",
}


class SnapshotOutdated(Exception):
    """Signale que l'étude ne correspond plus à l'empreinte revue."""


class SnapshotIntegrityError(Exception):
    """Signale une altération ou une indisponibilité du stockage."""


def prepare_snapshot_candidate(
    *,
    organization: Organization,
    study: Study,
    actor: User,
    expected_revision: int,
    reviewed_digest: str,
) -> StudySnapshot:
    """Stocke un candidat exactement conforme à l'aperçu revu."""
    try:
        storage = get_snapshot_storage()
    except SnapshotStorageError as error:
        raise SnapshotIntegrityError(str(error)) from error
    stored_prefix = ""
    try:
        with transaction.atomic():
            locked = _lock_study(
                organization=organization,
                study=study,
                expected_revision=expected_revision,
            )
            compilation = compile_study_inputs(locked)
            if not compilation.is_ready:
                raise ValidationError(
                    "Corrigez les blocages de l’étude avant de préparer le gel."
                )
            if compilation.review_digest != reviewed_digest:
                raise SnapshotOutdated(
                    "L’empreinte de l’étude a changé depuis sa vérification."
                )
            existing = StudySnapshot.objects.filter(
                study=locked,
                study_revision=locked.revision,
                review_digest=reviewed_digest,
                status=StudySnapshot.Status.CANDIDATE,
            ).first()
            if existing is not None:
                _verify_sources(existing)
                _verify_artifacts(existing)
                return existing
            version = (
                StudySnapshot.objects.filter(study=locked).aggregate(
                    latest=Max("version")
                )["latest"]
                or 0
            ) + 1
            snapshot = StudySnapshot.objects.create(
                organization=organization,
                study=locked,
                version=version,
                study_revision=locked.revision,
                review_digest=reviewed_digest,
                manifest_sha256="",
                storage_prefix="",
                compiler_version=COMPILER_VERSION,
                contract_version=CONTRACT_VERSION,
                created_by=actor,
            )
            materialized_files = {
                source.internal_name: verify_accepted_materialization(
                    source.assignment.source_file
                )
                for source in compilation.sources
            }
            for source in compilation.sources:
                assignment = source.assignment
                SnapshotSource.objects.create(
                    snapshot=snapshot,
                    individual=assignment.sample.individual,
                    sample=assignment.sample,
                    source_file=assignment.source_file,
                    assignment=assignment,
                    internal_name=source.internal_name,
                    sha256=assignment.source_file.sha256,
                    size_bytes=assignment.source_file.size_bytes,
                    materialized_sha256=(assignment.source_file.materialized_sha256),
                    materialized_size_bytes=(
                        assignment.source_file.materialized_size_bytes
                    ),
                    materialization_version=QUALIFICATION_VERSION,
                )
            manifest = _manifest_bytes(
                snapshot=snapshot,
                compiled_files=compilation.files,
                materialized_files=materialized_files,
                compiled_sources=compilation.sources,
            )
            files = {
                **compilation.files,
                **materialized_files,
                "snapshot.manifest.json": manifest,
            }
            receipts = storage.store_bundle(
                files=files,
                organization_id=organization.public_id,
                study_id=locked.public_id,
                snapshot_id=snapshot.public_id,
            )
            stored_prefix = (
                f"snapshots/{organization.public_id}/{locked.public_id}/"
                f"{snapshot.public_id}"
            )
            for receipt in receipts:
                SnapshotArtifact.objects.create(
                    snapshot=snapshot,
                    name=receipt.name,
                    storage_key=receipt.storage_key,
                    sha256=receipt.sha256,
                    size_bytes=receipt.size_bytes,
                    content_type=_content_type(receipt.name),
                )
                if receipt.name == "snapshot.manifest.json":
                    snapshot.manifest_sha256 = receipt.sha256
            snapshot.storage_prefix = stored_prefix
            snapshot.full_clean()
            snapshot.save(update_fields=("manifest_sha256", "storage_prefix"))
            _audit(snapshot=snapshot, actor=actor, action="snapshot.prepared")
            return snapshot
    except SnapshotStorageError as error:
        raise SnapshotIntegrityError(str(error)) from error
    except SourceQualificationFailure as error:
        raise SnapshotIntegrityError(error.message) from error
    except Exception:
        if stored_prefix:
            storage.delete_bundle(stored_prefix)
        raise


@transaction.atomic
def approve_snapshot(
    *,
    organization: Organization,
    snapshot: StudySnapshot,
    actor: User,
    expected_revision: int,
    reviewed_digest: str,
) -> StudySnapshot:
    """Approuve un candidat après recomputation et contrôle du stockage."""
    current = (
        StudySnapshot.objects.select_for_update()
        .select_related("study")
        .filter(pk=snapshot.pk, organization=organization)
        .first()
    )
    if current is None:
        raise ValidationError("L’instantané n’est pas accessible.")
    if current.status != StudySnapshot.Status.CANDIDATE:
        raise ValidationError("Seul un candidat peut être approuvé.")
    locked = _lock_study(
        organization=organization,
        study=current.study,
        expected_revision=expected_revision,
    )
    if (
        StudySnapshot.objects.select_for_update()
        .filter(
            study=locked,
            study_revision=locked.revision,
            status=StudySnapshot.Status.APPROVED,
        )
        .exclude(pk=current.pk)
        .exists()
    ):
        raise ValidationError("Cette révision possède déjà un instantané approuvé.")
    compilation = compile_study_inputs(locked)
    if (
        not compilation.is_ready
        or compilation.review_digest != reviewed_digest
        or compilation.review_digest != current.review_digest
        or locked.revision != current.study_revision
    ):
        raise SnapshotOutdated(
            "L’étude a changé depuis la préparation du candidat. "
            "Reprenez la vérification."
        )
    _verify_sources(current)
    _verify_artifacts(current)
    current.status = StudySnapshot.Status.APPROVED
    current.approved_by = actor
    current.approved_at = timezone.now()
    current.full_clean()
    current.save(update_fields=("status", "approved_by", "approved_at"))
    _audit(snapshot=current, actor=actor, action="snapshot.approved")
    return current


def read_snapshot_artifact(artifact: SnapshotArtifact) -> bytes:
    """Relit un artefact seulement si son empreinte et sa taille concordent."""
    try:
        content = get_snapshot_storage().read(artifact.storage_key)
    except SnapshotStorageError as error:
        raise SnapshotIntegrityError(str(error)) from error
    if (
        len(content) != artifact.size_bytes
        or hashlib.sha256(content).hexdigest() != artifact.sha256
    ):
        raise SnapshotIntegrityError("L’intégrité du fichier stocké est invalide.")
    return content


def _lock_study(
    *, organization: Organization, study: Study, expected_revision: int
) -> Study:
    locked = (
        Study.objects.select_for_update()
        .filter(pk=study.pk, organization=organization)
        .first()
    )
    if locked is None:
        raise ValidationError("L’étude n’est pas accessible.")
    if locked.revision != expected_revision:
        raise SnapshotOutdated("L’étude a changé depuis l’affichage de cette page.")
    return locked


def _manifest_bytes(
    *,
    snapshot: StudySnapshot,
    compiled_files: Mapping[str, bytes],
    materialized_files: Mapping[str, bytes],
    compiled_sources: tuple[CompiledSource, ...],
) -> bytes:
    bundled_files = {**compiled_files, **materialized_files}
    manifest = {
        "schema_version": "1.1.0",
        "snapshot_id": str(snapshot.public_id),
        "study_id": str(snapshot.study.public_id),
        "study_revision": snapshot.study_revision,
        "review_digest": snapshot.review_digest,
        "compiler_version": snapshot.compiler_version,
        "contract_version": snapshot.contract_version,
        "validation_status": snapshot.validation_status,
        "files": [
            {
                "name": name,
                "sha256": hashlib.sha256(bundled_files[name]).hexdigest(),
                "size_bytes": len(bundled_files[name]),
            }
            for name in sorted(bundled_files)
        ],
        "sources": [
            {
                "assignment_id": str(source.assignment.public_id),
                "sample_id": str(source.assignment.sample.public_id),
                "source_id": str(source.assignment.source_file.public_id),
                "original": {
                    "sha256": source.assignment.source_file.sha256,
                    "size_bytes": source.assignment.source_file.size_bytes,
                },
                "materialized": {
                    "format": "CHAS_ACPA_UTF8_TSV",
                    "internal_name": source.internal_name,
                    "qualification_version": QUALIFICATION_VERSION,
                    "sha256": source.assignment.source_file.materialized_sha256,
                    "size_bytes": (
                        source.assignment.source_file.materialized_size_bytes
                    ),
                },
            }
            for source in compiled_sources
        ],
    }
    return (
        json.dumps(manifest, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode("utf-8")


def _verify_sources(snapshot: StudySnapshot) -> None:
    pinned = list(
        snapshot.source_references.select_related("assignment", "sample", "source_file")
    )
    if any(source.assignment_id for source in pinned):
        _verify_assignment_sources(snapshot, pinned)
        return
    _verify_historical_sources(snapshot, pinned)


def _verify_assignment_sources(
    snapshot: StudySnapshot, pinned: list[SnapshotSource]
) -> None:
    active = {
        assignment.sample.individual_id: assignment
        for assignment in SampleSourceAssignment.objects.filter(
            study=snapshot.study,
            status=SampleSourceAssignment.Status.CONFIRMED,
            is_active=True,
            sample__is_active=True,
            sample__is_primary=True,
        ).select_related("sample__individual", "source_file")
    }
    if len(active) != len(pinned):
        raise SnapshotOutdated("Les sources confirmées de l’étude ont changé.")
    for source in pinned:
        assignment = active.get(source.individual_id)
        if (
            assignment is None
            or assignment.pk != source.assignment_id
            or assignment.sample_id != source.sample_id
            or assignment.source_file_id != source.source_file_id
            or not assignment.source_file.is_accepted_for_snapshot
            or assignment.source_file.sha256 != source.sha256
            or assignment.source_file.size_bytes != source.size_bytes
            or assignment.source_file.materialized_sha256 != source.materialized_sha256
            or assignment.source_file.materialized_size_bytes
            != source.materialized_size_bytes
            or source.materialization_version != QUALIFICATION_VERSION
        ):
            raise SnapshotOutdated(
                "Une source confirmée ne correspond plus au candidat."
            )
        try:
            verify_accepted_materialization(assignment.source_file)
        except SourceQualificationFailure as error:
            raise SnapshotOutdated(
                "L’intégrité d’une source confirmée a changé depuis le candidat."
            ) from error


def _verify_historical_sources(
    snapshot: StudySnapshot, pinned: list[SnapshotSource]
) -> None:
    active = {
        link.individual_id: link
        for link in IndividualSource.objects.filter(
            study=snapshot.study, is_active=True
        ).select_related("source_file")
    }
    if len(active) != len(pinned):
        raise SnapshotOutdated("Les sources actives de l’étude ont changé.")
    for source in pinned:
        link = active.get(source.individual_id)
        if (
            link is None
            or link.source_file_id != source.source_file_id
            or link.source_file.sha256 != source.sha256
            or link.source_file.size_bytes != source.size_bytes
        ):
            raise SnapshotOutdated("Une source active ne correspond plus au candidat.")


def _verify_artifacts(snapshot: StudySnapshot) -> None:
    artifacts = list(snapshot.artifacts.all())
    materialized_names = {
        source.internal_name
        for source in snapshot.source_references.all()
        if source.materialized_sha256
    }
    expected_names = set(CONTENT_TYPES) | materialized_names
    if {artifact.name for artifact in artifacts} != expected_names:
        raise SnapshotIntegrityError("Le manifest de fichiers est incomplet.")
    for artifact in artifacts:
        read_snapshot_artifact(artifact)
    artifacts_by_name = {artifact.name: artifact for artifact in artifacts}
    for source in snapshot.source_references.all():
        if source.materialized_sha256:
            artifact = artifacts_by_name[source.internal_name]
            if (
                artifact.sha256 != source.materialized_sha256
                or artifact.size_bytes != source.materialized_size_bytes
            ):
                raise SnapshotIntegrityError(
                    "Une source matérialisée ne correspond pas au manifest."
                )
    manifest = next(item for item in artifacts if item.name == "snapshot.manifest.json")
    if manifest.sha256 != snapshot.manifest_sha256:
        raise SnapshotIntegrityError("L’empreinte du manifest est invalide.")


def _audit(*, snapshot: StudySnapshot, actor: User, action: str) -> None:
    AuditEvent.objects.create(
        organization=snapshot.organization,
        actor=actor,
        action=action,
        target_type="study_snapshot",
        target_id=str(snapshot.public_id),
    )


def _content_type(name: str) -> str:
    if name.startswith("sources/"):
        return "text/tab-separated-values"
    return CONTENT_TYPES[name]
