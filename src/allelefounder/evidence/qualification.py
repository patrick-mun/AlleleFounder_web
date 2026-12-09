"""Qualification structurelle ACPA sans conversion scientifique."""

from __future__ import annotations

import csv
import hashlib
import io
from dataclasses import dataclass

from .models import SourceFile
from .storage import EvidenceStorageError, get_evidence_storage

QUALIFICATION_VERSION = "acpa-structure-v1"
REQUIRED_ACPA_COLUMNS = frozenset(
    {
        "Probe Set ID",
        "Forward Strand Base Calls",
        "dbSNP RS ID",
        "Chromosome",
        "Chromosomal Position",
    }
)


class SourceQualificationFailure(Exception):
    """Diagnostic stable et sûr d'une qualification interrompue."""

    def __init__(self, *, stage: str, code: str, message: str) -> None:
        super().__init__(message)
        self.stage = stage
        self.code = code
        self.message = message


@dataclass(frozen=True)
class QualifiedAcpaSource:
    """Résultat non sensible nécessaire au gel et octets canoniques en mémoire."""

    materialized_content: bytes
    materialized_sha256: str
    materialized_size_bytes: int
    array_type: str
    genomic_build: str
    row_count: int


def read_and_qualify_source(source: SourceFile) -> QualifiedAcpaSource:
    """Relit, vérifie puis qualifie une source depuis le stockage géré."""
    content = read_verified_source(source)
    return qualify_acpa_content(content, expected_assembly=source.study.assembly)


def read_verified_source(source: SourceFile) -> bytes:
    """Relit une source et contrôle l'empreinte obtenue lors du téléversement."""
    if not source.storage_key:
        raise SourceQualificationFailure(
            stage=SourceFile.QualificationStatus.STORAGE_VERIFIED,
            code="STORAGE_KEY_MISSING",
            message="La source stockée est indisponible.",
        )
    try:
        content = get_evidence_storage().read(source.storage_key)
    except EvidenceStorageError as error:
        raise SourceQualificationFailure(
            stage=SourceFile.QualificationStatus.STORAGE_VERIFIED,
            code="STORAGE_READ_FAILED",
            message="La source stockée est indisponible.",
        ) from error
    observed_sha256 = hashlib.sha256(content).hexdigest()
    if len(content) != source.size_bytes or observed_sha256 != source.sha256:
        raise SourceQualificationFailure(
            stage=SourceFile.QualificationStatus.STORAGE_VERIFIED,
            code="STORAGE_INTEGRITY_MISMATCH",
            message="La taille ou l’empreinte de la source stockée a changé.",
        )
    return content


def qualify_acpa_content(
    content: bytes, *, expected_assembly: str
) -> QualifiedAcpaSource:
    """Reconnaît et normalise un export ChAS ACPA sans interpréter ses appels."""
    if b"\x00" in content:
        raise SourceQualificationFailure(
            stage=SourceFile.QualificationStatus.FORMAT_RECOGNIZED,
            code="ACPA_BINARY_CONTENT",
            message="Le contenu n’est pas un export ACPA texte.",
        )
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise SourceQualificationFailure(
            stage=SourceFile.QualificationStatus.FORMAT_RECOGNIZED,
            code="ACPA_INVALID_UTF8",
            message="L’export ACPA doit être encodé en UTF-8.",
        ) from error

    lines = text.splitlines()
    header_index = _header_index(lines)
    if header_index is None or "\t" not in lines[header_index]:
        raise SourceQualificationFailure(
            stage=SourceFile.QualificationStatus.FORMAT_RECOGNIZED,
            code="ACPA_FORMAT_UNRECOGNIZED",
            message="Le format tabulé ChAS ACPA n’a pas été reconnu.",
        )

    array_type, genomic_build, row_count = _parse_acpa_structure(
        lines,
        header_index=header_index,
        expected_assembly=expected_assembly,
    )
    canonical = ("\n".join(lines) + "\n").encode("utf-8")
    return QualifiedAcpaSource(
        materialized_content=canonical,
        materialized_sha256=hashlib.sha256(canonical).hexdigest(),
        materialized_size_bytes=len(canonical),
        array_type=array_type,
        genomic_build=genomic_build,
        row_count=row_count,
    )


def verify_accepted_materialization(source: SourceFile) -> bytes:
    """Reproduit les octets qualifiés et vérifie leur empreinte enregistrée."""
    if not source.is_accepted_for_snapshot:
        raise SourceQualificationFailure(
            stage=SourceFile.QualificationStatus.ACCEPTED_FOR_SNAPSHOT,
            code="SOURCE_NOT_ACCEPTED",
            message="La source n’est pas acceptée pour un instantané.",
        )
    qualified = read_and_qualify_source(source)
    if (
        qualified.materialized_sha256 != source.materialized_sha256
        or qualified.materialized_size_bytes != source.materialized_size_bytes
        or qualified.array_type != source.array_type
        or qualified.genomic_build != source.genomic_build
        or qualified.row_count != source.row_count
        or source.qualification_version != QUALIFICATION_VERSION
    ):
        raise SourceQualificationFailure(
            stage=SourceFile.QualificationStatus.ACCEPTED_FOR_SNAPSHOT,
            code="MATERIALIZATION_MISMATCH",
            message="La matérialisation ACPA ne correspond plus à la qualification.",
        )
    return qualified.materialized_content


def _header_index(lines: list[str]) -> int | None:
    for index, line in enumerate(lines):
        if line.strip() and not line.lstrip().startswith("#"):
            return index
    return None


def _parse_acpa_structure(
    lines: list[str], *, header_index: int, expected_assembly: str
) -> tuple[str, str, int]:
    metadata = _metadata(lines[:header_index])
    array_type = metadata.get("Array Type Name", "").strip()
    genomic_build = metadata.get("UCSC Genomic Version", "").strip()
    if not array_type or not genomic_build:
        raise SourceQualificationFailure(
            stage=SourceFile.QualificationStatus.CONTENT_PARSED,
            code="ACPA_METADATA_MISSING",
            message="Les métadonnées ChAS ACPA obligatoires sont absentes.",
        )
    if _normalized_assembly(genomic_build) != _normalized_assembly(expected_assembly):
        raise SourceQualificationFailure(
            stage=SourceFile.QualificationStatus.CONTENT_PARSED,
            code="ACPA_ASSEMBLY_MISMATCH",
            message="L’assemblage de l’export ACPA diffère de celui de l’étude.",
        )

    reader = csv.reader(io.StringIO("\n".join(lines[header_index:])), delimiter="\t")
    header = next(reader, [])
    while header and not header[-1].strip():
        header.pop()
    normalized_header = [column.strip() for column in header]
    if len(normalized_header) != len(set(normalized_header)):
        raise SourceQualificationFailure(
            stage=SourceFile.QualificationStatus.CONTENT_PARSED,
            code="ACPA_DUPLICATE_COLUMNS",
            message="L’en-tête ACPA contient des colonnes dupliquées.",
        )
    if not REQUIRED_ACPA_COLUMNS.issubset(normalized_header):
        raise SourceQualificationFailure(
            stage=SourceFile.QualificationStatus.CONTENT_PARSED,
            code="ACPA_COLUMNS_MISSING",
            message="L’en-tête ACPA ne contient pas toutes les colonnes obligatoires.",
        )

    required_indexes = {
        normalized_header.index(name)
        for name in REQUIRED_ACPA_COLUMNS
        if name != "dbSNP RS ID"
    }
    row_count = 0
    for row in reader:
        if not row or not any(cell.strip() for cell in row):
            continue
        while len(row) > len(normalized_header) and not row[-1].strip():
            row.pop()
        if len(row) != len(normalized_header) or any(
            not row[index].strip() for index in required_indexes
        ):
            raise SourceQualificationFailure(
                stage=SourceFile.QualificationStatus.CONTENT_PARSED,
                code="ACPA_ROW_INVALID",
                message="Une ligne ACPA ne respecte pas la structure de l’en-tête.",
            )
        row_count += 1
    if row_count < 1:
        raise SourceQualificationFailure(
            stage=SourceFile.QualificationStatus.CONTENT_PARSED,
            code="ACPA_DATA_MISSING",
            message="L’export ACPA ne contient aucune ligne de données.",
        )
    return array_type, genomic_build, row_count


def _metadata(lines: list[str]) -> dict[str, str]:
    values: dict[str, str] = {}
    for line in lines:
        candidate = line.lstrip()
        if not candidate.startswith("#") or ":" not in candidate:
            continue
        key, value = candidate[1:].split(":", 1)
        values[key.strip()] = value.strip()
    return values


def _normalized_assembly(value: str) -> str:
    normalized = value.casefold().replace("_", "").replace("-", "")
    if normalized in {"hg37", "grch37"}:
        return "37"
    if normalized in {"hg38", "grch38"}:
        return "38"
    return normalized
