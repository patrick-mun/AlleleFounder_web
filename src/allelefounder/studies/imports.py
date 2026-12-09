"""Lecture sûre du registre CSV de témoins synthétiques."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import UploadedFile

from .models import Individual, stable_identifier

MAX_CONTROL_IMPORT_BYTES = 1_048_576
MAX_CONTROL_IMPORT_ROWS = 500
REQUIRED_COLUMNS = ("FID", "IID", "SAMPLE_ID")
OPTIONAL_COLUMNS = ("SEX", "LAB_ISSUER", "LAB_REFERENCE")


@dataclass(frozen=True)
class ControlImportRow:
    """Ligne de témoin validée, sans donnée clinique ni génotype."""

    family_code: str
    individual_code: str
    sample_id: str
    sex: str
    lab_issuer: str
    lab_reference: str


def parse_control_import(upload: UploadedFile) -> tuple[ControlImportRow, ...]:
    """Valide un CSV UTF-8 borné sans accepter de colonnes d'inférence."""
    if upload.size > MAX_CONTROL_IMPORT_BYTES:
        raise ValidationError("Le registre CSV ne doit pas dépasser 1 Mio.")
    try:
        content = upload.read().decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise ValidationError("Le registre doit être encodé en UTF-8.") from error
    reader = csv.DictReader(io.StringIO(content, newline=""))
    columns = tuple(reader.fieldnames or ())
    missing = set(REQUIRED_COLUMNS) - set(columns)
    unexpected = set(columns) - set((*REQUIRED_COLUMNS, *OPTIONAL_COLUMNS))
    if missing:
        raise ValidationError(
            "Colonnes obligatoires absentes : " + ", ".join(sorted(missing)) + "."
        )
    if unexpected:
        raise ValidationError(
            "Colonnes non autorisées : " + ", ".join(sorted(unexpected)) + "."
        )

    rows: list[ControlImportRow] = []
    seen_families: set[str] = set()
    seen_individuals: set[str] = set()
    seen_samples: set[str] = set()
    for line_number, raw in enumerate(reader, start=2):
        if len(rows) >= MAX_CONTROL_IMPORT_ROWS:
            raise ValidationError("Le registre est limité à 500 témoins par import.")
        family_code = (raw.get("FID") or "").strip()
        individual_code = (raw.get("IID") or "").strip()
        sample_id = (raw.get("SAMPLE_ID") or "").strip()
        sex = (raw.get("SEX") or Individual.Sex.UNKNOWN).strip().upper()
        lab_issuer = (raw.get("LAB_ISSUER") or "").strip()
        lab_reference = (raw.get("LAB_REFERENCE") or "").strip()
        try:
            stable_identifier(family_code)
            stable_identifier(individual_code)
            stable_identifier(sample_id)
        except ValidationError as error:
            raise ValidationError(
                f"Ligne {line_number} : FID, IID et SAMPLE_ID doivent être stables."
            ) from error
        if sex not in Individual.Sex.values:
            raise ValidationError(f"Ligne {line_number} : valeur SEX inconnue.")
        if bool(lab_issuer) != bool(lab_reference):
            raise ValidationError(
                f"Ligne {line_number} : LAB_ISSUER et LAB_REFERENCE vont ensemble."
            )
        if family_code in seen_families:
            raise ValidationError(
                f"Ligne {line_number} : chaque témoin doit avoir un FID distinct."
            )
        if individual_code in seen_individuals:
            raise ValidationError(
                f"Ligne {line_number} : IID dupliqué dans le fichier."
            )
        if sample_id in seen_samples:
            raise ValidationError(
                f"Ligne {line_number} : SAMPLE_ID dupliqué dans le fichier."
            )
        seen_families.add(family_code)
        seen_individuals.add(individual_code)
        seen_samples.add(sample_id)
        rows.append(
            ControlImportRow(
                family_code=family_code,
                individual_code=individual_code,
                sample_id=sample_id,
                sex=sex,
                lab_issuer=lab_issuer,
                lab_reference=lab_reference,
            )
        )
    if not rows:
        raise ValidationError("Le registre CSV ne contient aucun témoin.")
    return tuple(rows)
