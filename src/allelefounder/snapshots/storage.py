"""Stockage privé et atomique des fichiers compilés d'un instantané."""

from __future__ import annotations

import hashlib
import os
import shutil
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from uuid import UUID

from django.conf import settings

REQUIRED_ARTIFACT_NAMES = frozenset(
    {
        "samples.tsv",
        "variant.yaml",
        "genotypes.tsv",
        "pipeline.yaml",
        "snapshot.manifest.json",
    }
)


class SnapshotStorageError(Exception):
    """Échec de stockage sans exposition du chemin physique."""


@dataclass(frozen=True)
class SnapshotStorageReceipt:
    """Métadonnées d'intégrité d'un fichier stocké."""

    name: str
    storage_key: str
    sha256: str
    size_bytes: int


class FileSystemSnapshotStorage:
    """Adaptateur local utilisant uniquement des clés générées par le serveur."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def store_bundle(
        self,
        *,
        files: Mapping[str, bytes],
        organization_id: UUID,
        study_id: UUID,
        snapshot_id: UUID,
    ) -> tuple[SnapshotStorageReceipt, ...]:
        names = set(files)
        if not REQUIRED_ARTIFACT_NAMES.issubset(names) or not all(
            _is_allowed_artifact_name(name) for name in names
        ):
            raise SnapshotStorageError(
                "Le jeu de fichiers de l’instantané est invalide."
            )
        prefix = f"snapshots/{organization_id}/{study_id}/{snapshot_id}"
        target = self._resolve_key(prefix)
        target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        temporary = Path(tempfile.mkdtemp(prefix=".snapshot-", dir=target.parent))
        receipts: list[SnapshotStorageReceipt] = []
        try:
            os.chmod(temporary, 0o700)
            for name in sorted(files):
                content = files[name]
                destination = temporary / name
                destination.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
                with destination.open("xb") as stream:
                    os.chmod(destination, 0o600)
                    stream.write(content)
                    stream.flush()
                    os.fsync(stream.fileno())
                receipts.append(
                    SnapshotStorageReceipt(
                        name=name,
                        storage_key=f"{prefix}/{name}",
                        sha256=hashlib.sha256(content).hexdigest(),
                        size_bytes=len(content),
                    )
                )
            if target.exists() or target.is_symlink():
                raise SnapshotStorageError("La clé de l’instantané existe déjà.")
            os.replace(temporary, target)
        except Exception:
            shutil.rmtree(temporary, ignore_errors=True)
            raise
        return tuple(receipts)

    def read(self, storage_key: str) -> bytes:
        target = self._resolve_key(storage_key)
        if target.is_symlink() or not target.is_file():
            raise SnapshotStorageError("Le fichier de l’instantané est indisponible.")
        return target.read_bytes()

    def delete_bundle(self, storage_prefix: str) -> None:
        target = self._resolve_key(storage_prefix)
        if target.is_symlink():
            raise SnapshotStorageError("Un lien symbolique est interdit.")
        if target.exists():
            shutil.rmtree(target)

    def _resolve_key(self, storage_key: str) -> Path:
        key = PurePosixPath(storage_key)
        if key.is_absolute() or ".." in key.parts or "\\" in storage_key:
            raise SnapshotStorageError("La clé de stockage est invalide.")
        if any(not part or part in {".", ".."} for part in key.parts):
            raise SnapshotStorageError("La clé de stockage est invalide.")
        root = self.root.resolve()
        root.mkdir(parents=True, exist_ok=True, mode=0o700)
        target = root.joinpath(*key.parts)
        try:
            target.relative_to(root)
        except ValueError as error:
            raise SnapshotStorageError("La clé sort de la racine autorisée.") from error
        return target


def get_snapshot_storage() -> FileSystemSnapshotStorage:
    """Construit l'adaptateur configuré sans exposer son chemin aux vues."""
    root = settings.SNAPSHOT_STORAGE_ROOT
    if root is None:
        raise SnapshotStorageError("Le stockage des instantanés n’est pas configuré.")
    return FileSystemSnapshotStorage(Path(root))


def _is_allowed_artifact_name(name: str) -> bool:
    if name in REQUIRED_ARTIFACT_NAMES:
        return True
    path = PurePosixPath(name)
    return bool(
        not path.is_absolute()
        and len(path.parts) == 2
        and path.parts[0] == "sources"
        and path.parts[1].endswith(".acpa.txt")
        and path.parts[1] not in {".acpa.txt", "..acpa.txt"}
        and "\\" not in name
    )
