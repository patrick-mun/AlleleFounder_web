"""Port de stockage opaque pour les sources génétiques synthétiques."""

from __future__ import annotations

import hashlib
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Protocol
from uuid import UUID

from django.conf import settings


class ChunkedUpload(Protocol):
    """Flux segmenté accepté par l'adaptateur de stockage."""

    def chunks(self, chunk_size: int | None = None): ...

    def seek(self, offset: int) -> int: ...


class EvidenceStorageError(Exception):
    """Échec de stockage sans exposition du chemin physique."""


@dataclass(frozen=True)
class StorageReceipt:
    """Reçu d'intégrité retourné après une écriture atomique."""

    storage_key: str
    sha256: str
    size_bytes: int


class EvidenceStorage(Protocol):
    """Interface indépendante du backend physique."""

    def store(
        self,
        *,
        upload: ChunkedUpload,
        organization_id: UUID,
        study_id: UUID,
        source_id: UUID,
    ) -> StorageReceipt: ...

    def delete(self, storage_key: str) -> None: ...


class FileSystemEvidenceStorage:
    """Adaptateur local utilisant exclusivement des clés générées."""

    def __init__(self, root: Path, max_bytes: int) -> None:
        self.root = root
        self.max_bytes = max_bytes

    def store(
        self,
        *,
        upload: ChunkedUpload,
        organization_id: UUID,
        study_id: UUID,
        source_id: UUID,
    ) -> StorageReceipt:
        key = f"quarantine/{organization_id}/{study_id}/{source_id}.blob"
        target = self._resolve_key(key)
        target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        self._assert_inside_root(target.parent.resolve())
        descriptor, temporary_name = tempfile.mkstemp(
            prefix=".upload-", dir=target.parent
        )
        temporary = Path(temporary_name)
        digest = hashlib.sha256()
        size_bytes = 0
        try:
            os.fchmod(descriptor, 0o600)
            upload.seek(0)
            with os.fdopen(descriptor, "wb") as destination:
                for chunk in upload.chunks():
                    size_bytes += len(chunk)
                    if size_bytes > self.max_bytes:
                        raise EvidenceStorageError("La limite de taille est dépassée.")
                    digest.update(chunk)
                    destination.write(chunk)
                destination.flush()
                os.fsync(destination.fileno())
            if size_bytes < 1:
                raise EvidenceStorageError("Le fichier est vide.")
            if target.exists() or target.is_symlink():
                raise EvidenceStorageError("La clé de stockage existe déjà.")
            os.replace(temporary, target)
        except Exception:
            temporary.unlink(missing_ok=True)
            raise
        return StorageReceipt(
            storage_key=key,
            sha256=digest.hexdigest(),
            size_bytes=size_bytes,
        )

    def delete(self, storage_key: str) -> None:
        target = self._resolve_key(storage_key)
        if target.is_symlink():
            raise EvidenceStorageError("Un lien symbolique est interdit.")
        target.unlink(missing_ok=True)

    def _resolve_key(self, storage_key: str) -> Path:
        key = PurePosixPath(storage_key)
        if key.is_absolute() or ".." in key.parts or "\\" in storage_key:
            raise EvidenceStorageError("La clé de stockage est invalide.")
        if any(not part or part in {".", ".."} for part in key.parts):
            raise EvidenceStorageError("La clé de stockage est invalide.")
        root = self.root.resolve()
        root.mkdir(parents=True, exist_ok=True, mode=0o700)
        target = root.joinpath(*key.parts)
        self._assert_inside_root(target)
        return target

    def _assert_inside_root(self, path: Path) -> None:
        root = self.root.resolve()
        try:
            path.relative_to(root)
        except ValueError as error:
            raise EvidenceStorageError("La clé sort de la racine autorisée.") from error


def get_evidence_storage() -> EvidenceStorage:
    """Construit l'adaptateur configuré sans exposer son chemin aux vues."""
    root = settings.EVIDENCE_STORAGE_ROOT
    if root is None:
        raise EvidenceStorageError("Le stockage des preuves n’est pas configuré.")
    return FileSystemEvidenceStorage(
        root=Path(root), max_bytes=settings.EVIDENCE_MAX_UPLOAD_BYTES
    )
