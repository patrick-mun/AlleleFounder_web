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
from allelefounder.evidence.models import IndividualSource
from allelefounder.studies.models import Study

from .compiler import (
    COMPILER_VERSION,
    CONTRACT_VERSION,
    compile_study_inputs,
    source_internal_name,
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
            source_links = list(
                IndividualSource.objects.filter(study=locked, is_active=True)
                .select_related("individual__family", "source_file")
                .order_by(
                    "individual__family__family_code", "individual__individual_code"
                )
            )
            for link in source_links:
                SnapshotSource.objects.create(
                    snapshot=snapshot,
                    individual=link.individual,
                    source_file=link.source_file,
                    internal_name=source_internal_name(link.individual),
                    sha256=link.source_file.sha256,
                    size_bytes=link.source_file.size_bytes,
                )
            manifest = _manifest_bytes(
                snapshot=snapshot,
                compiled_files=compilation.files,
                source_links=source_links,
            )
            files = {**compilation.files, "snapshot.manifest.json": manifest}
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
                    content_type=CONTENT_TYPES[receipt.name],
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
    source_links: list[IndividualSource],
) -> bytes:
    manifest = {
        "schema_version": "1.0.0",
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
                "sha256": hashlib.sha256(compiled_files[name]).hexdigest(),
                "size_bytes": len(compiled_files[name]),
            }
            for name in sorted(compiled_files)
        ],
        "sources": [
            {
                "internal_name": source_internal_name(link.individual),
                "source_id": str(link.source_file.public_id),
                "sha256": link.source_file.sha256,
                "size_bytes": link.source_file.size_bytes,
            }
            for link in source_links
        ],
    }
    return (
        json.dumps(manifest, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode("utf-8")


def _verify_sources(snapshot: StudySnapshot) -> None:
    active = {
        link.individual_id: link
        for link in IndividualSource.objects.filter(
            study=snapshot.study, is_active=True
        ).select_related("source_file")
    }
    pinned = list(snapshot.source_references.all())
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
    if {artifact.name for artifact in artifacts} != set(CONTENT_TYPES):
        raise SnapshotIntegrityError("Le manifest de fichiers est incomplet.")
    for artifact in artifacts:
        read_snapshot_artifact(artifact)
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
