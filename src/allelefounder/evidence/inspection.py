"""Contrôles techniques bornés des dépôts, sans validation scientifique."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePath
from typing import Protocol

from django.conf import settings


class UploadedEvidence(Protocol):
    """Surface minimale d'un fichier reçu par Django."""

    name: str
    size: int
    content_type: str | None

    def read(self, size: int = -1) -> bytes: ...

    def seek(self, offset: int) -> int: ...


class EvidenceInspectionError(Exception):
    """Erreur technique sûre à présenter sans contenu du fichier."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class InspectionResult:
    """Métadonnées non sensibles reconnues avant stockage."""

    display_name: str
    detected_format: str
    declared_content_type: str


def inspect_uploaded_evidence(upload: UploadedEvidence) -> InspectionResult:
    """Valide nom, taille et enveloppe texte d'un fichier synthétique."""
    display_name = _validate_display_name(upload.name)
    declared_content_type = upload.content_type or "application/octet-stream"
    if declared_content_type.casefold() not in {
        "application/csv",
        "application/octet-stream",
        "text/comma-separated-values",
        "text/csv",
        "text/plain",
        "text/tab-separated-values",
    }:
        raise EvidenceInspectionError(
            "UNSUPPORTED_CONTENT_TYPE",
            "Le type déclaré n’est pas compatible avec un fichier texte délimité.",
        )
    if upload.size < 1:
        raise EvidenceInspectionError("EMPTY_FILE", "Le fichier est vide.")
    if upload.size > settings.EVIDENCE_MAX_UPLOAD_BYTES:
        raise EvidenceInspectionError(
            "FILE_TOO_LARGE",
            "Le fichier dépasse la limite autorisée pour les données synthétiques.",
        )

    sample = upload.read(min(upload.size, 65_536))
    upload.seek(0)
    if b"\x00" in sample:
        raise EvidenceInspectionError(
            "BINARY_CONTENT", "Le contenu binaire n’est pas accepté dans ce lot."
        )
    try:
        text_sample = sample.decode("utf-8")
    except UnicodeDecodeError as error:
        raise EvidenceInspectionError(
            "INVALID_UTF8", "Le fichier doit être encodé en UTF-8."
        ) from error

    nonempty_lines = [line for line in text_sample.splitlines() if line.strip()]
    if len(nonempty_lines) < 2:
        raise EvidenceInspectionError(
            "MALFORMED_TEXT",
            "Le fichier doit contenir un en-tête et au moins une ligne de données.",
        )
    if not any(delimiter in nonempty_lines[0] for delimiter in ("\t", ",", ";")):
        raise EvidenceInspectionError(
            "UNRECOGNIZED_DELIMITER",
            "L’en-tête doit utiliser une tabulation, une virgule ou un point-virgule.",
        )
    return InspectionResult(
        display_name=display_name,
        detected_format="DELIMITED_TEXT",
        declared_content_type=declared_content_type,
    )


def _validate_display_name(name: str) -> str:
    if not name or len(name) > 180:
        raise EvidenceInspectionError("INVALID_NAME", "Le nom du fichier est invalide.")
    if "/" in name or "\\" in name or ".." in name:
        raise EvidenceInspectionError(
            "UNSAFE_NAME", "Le nom du fichier contient un chemin interdit."
        )
    if PurePath(name).name != name or name.startswith("."):
        raise EvidenceInspectionError(
            "UNSAFE_NAME", "Le nom du fichier contient un chemin interdit."
        )
    suffix = PurePath(name).suffix.casefold()
    if suffix not in settings.EVIDENCE_ALLOWED_EXTENSIONS:
        raise EvidenceInspectionError(
            "UNSUPPORTED_EXTENSION",
            "Seuls les fichiers .txt, .tsv et .csv sont acceptés dans ce lot.",
        )
    return name
