"""Compilation déterministe locale, sans appel au moteur scientifique."""

from __future__ import annotations

import csv
import hashlib
import io
import json
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from allelefounder.evidence.models import IndividualSource, TargetGenotypeEvidence
from allelefounder.studies.models import Individual, Study, TargetVariant

CONTRACT_VERSION = "1.0.0"
COMPILER_VERSION = "allelefounder-web-v1"
SAMPLE_COLUMNS = (
    "SAMPLE_ID",
    "SOURCE_FILE",
    "FID",
    "IID",
    "PID",
    "MID",
    "SEX",
    "CLINICAL_STATUS",
    "GROUP_LABEL",
    "TARGET_GENOTYPE",
    "TARGET_GENOTYPE_SOURCE",
    "ARRAY_BATCH",
    "INCLUDE_GENOMEWIDE",
    "INCLUDE_TARGET_CHROMOSOME",
    "NOTES_CODE",
)
GENOTYPE_COLUMNS = ("SAMPLE_ID", "GENOTYPE", "GENOTYPE_SOURCE", "MEASUREMENT_METHOD")


@dataclass(frozen=True)
class CompilationDiagnostic:
    """Constat local sûr, associé à l'étape où le corriger."""

    code: str
    message: str
    step: str


@dataclass(frozen=True)
class CompilationResult:
    """Aperçu canonique et diagnostics d'une révision d'étude."""

    files: Mapping[str, bytes]
    diagnostics: tuple[CompilationDiagnostic, ...]
    review_digest: str

    @property
    def is_ready(self) -> bool:
        return not self.diagnostics


def compile_study_inputs(study: Study) -> CompilationResult:
    """Compile les quatre entrées V2 ou retourne les blocages locaux."""
    target = TargetVariant.objects.filter(study=study).first()
    individuals = list(
        Individual.objects.filter(study=study)
        .select_related("family", "father", "mother")
        .order_by("family__family_code", "individual_code")
    )
    links = {
        link.individual_id: link
        for link in IndividualSource.objects.filter(study=study, is_active=True)
        .select_related("source_file")
        .order_by("individual_id")
    }
    evidence = {
        item.individual_id: item
        for item in TargetGenotypeEvidence.objects.filter(study=study, is_active=True)
        .select_related("individual_source")
        .order_by("individual_id")
    }
    diagnostics = _diagnose(target, individuals, links, evidence)
    if diagnostics or target is None:
        return CompilationResult(MappingProxyType({}), diagnostics, "")

    files = {
        "samples.tsv": _samples_tsv(individuals, links),
        "variant.yaml": _variant_yaml(target),
        "genotypes.tsv": _genotypes_tsv(individuals, evidence),
        "pipeline.yaml": _pipeline_yaml(study, target),
    }
    digest = hashlib.sha256(
        b"".join(name.encode() + b"\0" + files[name] for name in sorted(files))
    ).hexdigest()
    return CompilationResult(MappingProxyType(files), (), digest)


def _diagnose(
    target: TargetVariant | None,
    individuals: list[Individual],
    links: dict[int, IndividualSource],
    evidence: dict[int, TargetGenotypeEvidence],
) -> tuple[CompilationDiagnostic, ...]:
    diagnostics: list[CompilationDiagnostic] = []
    if target is None:
        diagnostics.append(
            CompilationDiagnostic(
                "TARGET_MISSING", "La variante cible n’est pas renseignée.", "target"
            )
        )
    elif not target.is_validation_complete:
        diagnostics.append(
            CompilationDiagnostic(
                "TARGET_VALIDATION_PENDING",
                (
                    "La cible doit être confirmée par une validation interne "
                    "documentée, par exemple Sanger ou TaqMan."
                ),
                "target",
            )
        )
    if not individuals:
        diagnostics.append(
            CompilationDiagnostic(
                "INDIVIDUALS_MISSING", "Aucun individu n’est déclaré.", "families"
            )
        )
    for individual in individuals:
        link = links.get(individual.pk)
        proof = evidence.get(individual.pk)
        if link is None:
            diagnostics.append(
                CompilationDiagnostic(
                    "SOURCE_MISSING",
                    "Une source active manque pour au moins un individu.",
                    "sources",
                )
            )
        if proof is None:
            diagnostics.append(
                CompilationDiagnostic(
                    "GENOTYPE_MISSING",
                    "Une preuve cible active manque pour au moins un individu.",
                    "genotypes",
                )
            )
        elif link is None or proof.individual_source_id != link.pk:
            diagnostics.append(
                CompilationDiagnostic(
                    "GENOTYPE_SOURCE_STALE",
                    (
                        "Une preuve cible ne référence pas la source active de son "
                        "individu."
                    ),
                    "genotypes",
                )
            )
    unique = {(item.code, item.step) for item in diagnostics}
    return tuple(
        next(item for item in diagnostics if (item.code, item.step) == key)
        for key in sorted(unique)
    )


def _samples_tsv(
    individuals: list[Individual], links: dict[int, IndividualSource]
) -> bytes:
    rows = []
    for individual in individuals:
        rows.append(
            {
                "SAMPLE_ID": individual.sample_id,
                "SOURCE_FILE": source_internal_name(individual),
                "FID": individual.family.family_code,
                "IID": individual.individual_code,
                "PID": individual.father.individual_code if individual.father else "0",
                "MID": individual.mother.individual_code if individual.mother else "0",
                "SEX": individual.sex,
                "CLINICAL_STATUS": individual.clinical_status,
                "GROUP_LABEL": individual.group_label,
                "TARGET_GENOTYPE": "",
                "TARGET_GENOTYPE_SOURCE": "",
                "ARRAY_BATCH": individual.array_batch,
                "INCLUDE_GENOMEWIDE": str(individual.include_genomewide).lower(),
                "INCLUDE_TARGET_CHROMOSOME": str(
                    individual.include_target_chromosome
                ).lower(),
                "NOTES_CODE": individual.notes_code,
            }
        )
    return _tsv(SAMPLE_COLUMNS, rows)


def _genotypes_tsv(
    individuals: list[Individual], evidence: dict[int, TargetGenotypeEvidence]
) -> bytes:
    return _tsv(
        GENOTYPE_COLUMNS,
        [
            {
                "SAMPLE_ID": individual.sample_id,
                "GENOTYPE": evidence[individual.pk].genotype,
                "GENOTYPE_SOURCE": evidence[individual.pk].genotype_source,
                "MEASUREMENT_METHOD": evidence[individual.pk].measurement_method,
            }
            for individual in individuals
        ],
    )


def _tsv(columns: tuple[str, ...], rows: list[dict[str, str]]) -> bytes:
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(
        stream, fieldnames=columns, delimiter="\t", lineterminator="\n"
    )
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode("utf-8")


def source_internal_name(individual: Individual) -> str:
    """Retourne le nom interne stable de la source dans un instantané."""
    return f"sources/{individual.family.family_code}__{individual.individual_code}.txt"


def _variant_yaml(target: TargetVariant) -> bytes:
    validation_source = _target_validation_source(target)
    validated_at = target.validated_at
    if validated_at is None:
        raise ValueError("La validation interne de la cible est incomplète.")
    values = {
        "schema_version": CONTRACT_VERSION,
        "assembly": target.assembly,
        "gene": target.gene,
        "chromosome": target.chromosome,
        "position_bp": target.position_bp,
        "ref": target.ref,
        "alt": target.alt,
        "transcript": target.transcript,
        "hgvs_c": target.hgvs_c,
        "hgvs_p": target.hgvs_p or None,
        "project_variant_id": target.project_variant_id,
        "rsid": target.rsid or None,
    }
    lines = [f"{key}: {_yaml_scalar(value)}" for key, value in values.items()]
    lines.extend(
        [
            "reference_validation:",
            "  status: CONFIRMED",
            f"  source_id: {_yaml_scalar(validation_source)}",
            f"  confirmed_at: {_yaml_scalar(validated_at.isoformat())}",
            "annotation_validation:",
            "  status: CONFIRMED",
            f"  source_id: {_yaml_scalar(validation_source)}",
            f"  confirmed_at: {_yaml_scalar(validated_at.isoformat())}",
        ]
    )
    return ("\n".join(lines) + "\n").encode()


def _target_validation_source(target: TargetVariant) -> str:
    """Produit l'identifiant auditable attendu par le contrat moteur V2."""
    method = target.validation_method
    if target.validation_method == TargetVariant.ValidationMethod.OTHER:
        method = target.validation_method_details
    if target.validation_reference:
        return f"{method}:{target.validation_reference}"
    return method


def _pipeline_yaml(study: Study, target: TargetVariant) -> bytes:
    lines = [
        f"schema_version: {CONTRACT_VERSION}",
        "project:",
        f"  project_id: {_yaml_scalar(study.code)}",
        f"  assembly: {study.assembly}",
        "target:",
        f"  gene: {_yaml_scalar(target.gene)}",
        f"  chromosome: {target.chromosome}",
        f"  position_bp: {target.position_bp}",
        f"  ref: {target.ref}",
        f"  alt: {target.alt}",
        f"  transcript: {_yaml_scalar(target.transcript)}",
        f"  project_variant_id: {_yaml_scalar(target.project_variant_id)}",
        f"  rsid: {_yaml_scalar(target.rsid or None)}",
        "inputs:",
        "  acpa_samples_dir: sources",
        "  sample_metadata: samples.tsv",
        "  target_variant_metadata: variant.yaml",
        "  target_variant_genotypes: genotypes.tsv",
        "  genetic_map: null",
        "  genetic_map_catalog: null",
        "  reference_panel_catalog: null",
        "tools:",
        "  plink: null",
        "  king: null",
        "  bcftools: null",
        "  rscript: null",
        "  phasing_adapter: null",
        "  local_ibd_adapter: null",
        "  explicit_ibd_adapters: null",
        "policies:",
        "  overwrite_inputs: false",
        "  allow_clinical_genotype_inference: false",
        "  pseudonymize_figures: true",
        "  stop_on_critical_warning: true",
        "stages:",
        "  initialize_run:",
        "    enabled: true",
        "    parameters: {}",
    ]
    return ("\n".join(lines) + "\n").encode()


def _yaml_scalar(value: object) -> str:
    if value is None:
        return "null"
    if isinstance(value, int):
        return str(value)
    return json.dumps(str(value), ensure_ascii=False)
