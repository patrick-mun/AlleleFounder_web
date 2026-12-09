"""Publication et résolution du catalogue d'analyse de la plateforme."""

from __future__ import annotations

import copy
import hashlib
import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from allelefounder.accounts.models import AuditEvent, User
from allelefounder.studies.models import Study

from .models import (
    AnalysisProfileVersion,
    EngineRelease,
    ProfileEngineCompatibility,
    ReferenceAssetCompatibility,
    ReferenceAssetVersion,
)

CONFIGURATION_SECTIONS = {
    "schema_version",
    "project",
    "target",
    "inputs",
    "tools",
    "policies",
    "stages",
}
TRUSTED_CONTEXT_SECTIONS = {"project", "target", "inputs"}
PARAMETER_PATH_PATTERN = re.compile(
    r"^stages\.([A-Za-z0-9][A-Za-z0-9._-]*)\.parameters\."
    r"([A-Za-z0-9][A-Za-z0-9._-]*)$"
)
PARAMETER_DEFINITION_KEYS = {
    "path",
    "label",
    "help_text",
    "type",
    "required",
    "minimum",
    "maximum",
    "choices",
}


class CatalogValidationError(Exception):
    """Erreur sûre empêchant une publication ou une résolution."""


@dataclass(frozen=True)
class ResolvedProfileConfiguration:
    """Configuration canonique produite sans lancer le moteur."""

    document: dict[str, Any]
    sha256: str


@dataclass(frozen=True)
class ResolvedReferenceSelection:
    """Manifest de références résolu sans URL ni chemin d'infrastructure."""

    document: dict[str, Any]
    sha256: str


@transaction.atomic
def publish_analysis_profile(
    *, profile: AnalysisProfileVersion, actor: User
) -> AnalysisProfileVersion:
    """Valide, empreinte et publie définitivement une version de profil."""
    locked = AnalysisProfileVersion.objects.select_for_update().get(pk=profile.pk)
    if locked.status != AnalysisProfileVersion.Status.DRAFT:
        raise CatalogValidationError("Seul un profil brouillon peut être publié.")
    _validate_profile(locked)
    locked.content_sha256 = _canonical_sha256(_profile_payload(locked))
    locked.status = AnalysisProfileVersion.Status.PUBLISHED
    locked.published_by = actor
    locked.published_at = timezone.now()
    locked.full_clean()
    locked.save(
        update_fields=(
            "content_sha256",
            "status",
            "published_by",
            "published_at",
        )
    )
    _audit(actor=actor, action="analysis_profile.published", target=locked)
    return locked


@transaction.atomic
def qualify_engine_release(
    *, engine_release: EngineRelease, actor: User
) -> EngineRelease:
    """Qualifie une release seulement après déclaration de compatibilités valides."""
    locked = EngineRelease.objects.select_for_update().get(pk=engine_release.pk)
    if locked.status != EngineRelease.Status.DRAFT:
        raise CatalogValidationError("Seule une release brouillon peut être qualifiée.")
    compatibilities = list(
        locked.profile_compatibilities.select_related("profile").all()
    )
    if not compatibilities:
        raise CatalogValidationError(
            "Déclarez au moins une compatibilité avec un profil publié."
        )
    for compatibility in compatibilities:
        try:
            compatibility.full_clean()
        except ValidationError as error:
            raise CatalogValidationError(
                "Une compatibilité profil–release est invalide."
            ) from error
    _validate_release(locked)
    locked.content_sha256 = _canonical_sha256(_release_payload(locked))
    locked.status = EngineRelease.Status.QUALIFIED
    locked.qualified_by = actor
    locked.qualified_at = timezone.now()
    locked.full_clean()
    locked.save(
        update_fields=(
            "content_sha256",
            "status",
            "qualified_by",
            "qualified_at",
        )
    )
    _audit(actor=actor, action="engine_release.qualified", target=locked)
    return locked


@transaction.atomic
def qualify_reference_asset(
    *, reference_asset: ReferenceAssetVersion, actor: User
) -> ReferenceAssetVersion:
    """Contrôle et empreinte les métadonnées d'une référence externe."""
    locked = ReferenceAssetVersion.objects.select_for_update().get(
        pk=reference_asset.pk
    )
    if locked.status != ReferenceAssetVersion.Status.DRAFT:
        raise CatalogValidationError(
            "Seule une référence brouillon peut être qualifiée."
        )
    _validate_reference_asset(locked)
    locked.manifest_sha256 = _canonical_sha256(_reference_manifest_payload(locked))
    locked.status = ReferenceAssetVersion.Status.QUALIFIED
    locked.qualified_by = actor
    locked.qualified_at = timezone.now()
    locked.full_clean()
    locked.save(
        update_fields=(
            "manifest_sha256",
            "status",
            "qualified_by",
            "qualified_at",
        )
    )
    _audit(actor=actor, action="reference_asset.qualified", target=locked)
    return locked


@transaction.atomic
def publish_reference_asset(
    *, reference_asset: ReferenceAssetVersion, actor: User
) -> ReferenceAssetVersion:
    """Publie une référence uniquement pour des triplets explicitement qualifiés."""
    locked = ReferenceAssetVersion.objects.select_for_update().get(
        pk=reference_asset.pk
    )
    if locked.status != ReferenceAssetVersion.Status.QUALIFIED:
        raise CatalogValidationError("Seule une référence qualifiée peut être publiée.")
    compatibilities = list(
        locked.compatibilities.select_related(
            "profile_engine_compatibility__profile",
            "profile_engine_compatibility__engine_release",
        )
    )
    if not compatibilities:
        raise CatalogValidationError(
            "Déclarez au moins une compatibilité profil–release–assemblage."
        )
    for compatibility in compatibilities:
        try:
            compatibility.full_clean()
        except ValidationError as error:
            raise CatalogValidationError(
                "Une compatibilité de référence est invalide."
            ) from error
    locked.content_sha256 = _canonical_sha256(
        _reference_publication_payload(locked, compatibilities)
    )
    locked.status = ReferenceAssetVersion.Status.PUBLISHED
    locked.published_by = actor
    locked.published_at = timezone.now()
    locked.full_clean()
    locked.save(
        update_fields=(
            "content_sha256",
            "status",
            "published_by",
            "published_at",
        )
    )
    _audit(actor=actor, action="reference_asset.published", target=locked)
    return locked


@transaction.atomic
def withdraw_analysis_profile(
    *, profile: AnalysisProfileVersion, actor: User
) -> AnalysisProfileVersion:
    """Retire un profil des nouveaux plans sans supprimer son contrat publié."""
    locked = AnalysisProfileVersion.objects.select_for_update().get(pk=profile.pk)
    if locked.status != AnalysisProfileVersion.Status.PUBLISHED:
        raise CatalogValidationError("Seul un profil publié peut être retiré.")
    locked.status = AnalysisProfileVersion.Status.WITHDRAWN
    locked.withdrawn_at = timezone.now()
    locked.save(update_fields=("status", "withdrawn_at"))
    _audit(actor=actor, action="analysis_profile.withdrawn", target=locked)
    return locked


@transaction.atomic
def withdraw_engine_release(
    *, engine_release: EngineRelease, actor: User
) -> EngineRelease:
    """Retire une release des nouveaux plans sans altérer les usages historiques."""
    locked = EngineRelease.objects.select_for_update().get(pk=engine_release.pk)
    if locked.status != EngineRelease.Status.QUALIFIED:
        raise CatalogValidationError("Seule une release qualifiée peut être retirée.")
    locked.status = EngineRelease.Status.WITHDRAWN
    locked.withdrawn_at = timezone.now()
    locked.save(update_fields=("status", "withdrawn_at"))
    _audit(actor=actor, action="engine_release.withdrawn", target=locked)
    return locked


@transaction.atomic
def withdraw_reference_asset(
    *, reference_asset: ReferenceAssetVersion, actor: User
) -> ReferenceAssetVersion:
    """Retire une référence des nouveaux plans sans altérer son contrat."""
    locked = ReferenceAssetVersion.objects.select_for_update().get(
        pk=reference_asset.pk
    )
    if locked.status != ReferenceAssetVersion.Status.PUBLISHED:
        raise CatalogValidationError("Seule une référence publiée peut être retirée.")
    locked.status = ReferenceAssetVersion.Status.WITHDRAWN
    locked.withdrawn_at = timezone.now()
    locked.save(update_fields=("status", "withdrawn_at"))
    _audit(actor=actor, action="reference_asset.withdrawn", target=locked)
    return locked


def resolve_reference_selection(
    *,
    profile: AnalysisProfileVersion,
    engine_release: EngineRelease,
    assembly: str,
    reference_assets: Iterable[ReferenceAssetVersion],
) -> ResolvedReferenceSelection:
    """Résout des références publiées sans accepter d'adresse fournie par l'usager."""
    assets = list(reference_assets)
    usages = [asset.usage for asset in assets]
    if len(usages) != len(set(usages)):
        raise CatalogValidationError(
            "Une seule référence peut être sélectionnée pour chaque usage."
        )
    matrix = ProfileEngineCompatibility.objects.filter(
        profile=profile,
        engine_release=engine_release,
        assembly=assembly,
    ).first()
    if matrix is None:
        raise CatalogValidationError(
            "Le profil et la release ne sont pas compatibles pour cet assemblage."
        )
    resolved_assets: list[dict[str, Any]] = []
    for asset in sorted(assets, key=lambda item: (item.usage, item.code, item.version)):
        if asset.status != ReferenceAssetVersion.Status.PUBLISHED:
            raise CatalogValidationError(
                "Une référence sélectionnée n’est pas publiée."
            )
        if asset.assembly != assembly:
            raise CatalogValidationError(
                "L’assemblage d’une référence sélectionnée est incompatible."
            )
        if not ReferenceAssetCompatibility.objects.filter(
            reference_asset=asset,
            profile_engine_compatibility=matrix,
        ).exists():
            raise CatalogValidationError(
                "Une référence sélectionnée n’est pas compatible avec ce plan."
            )
        resolved_assets.append(
            {
                "public_id": str(asset.public_id),
                "code": asset.code,
                "version": asset.version,
                "usage": asset.usage,
                "assembly": asset.assembly,
                "location_key": asset.location_key,
                "manifest_sha256": asset.manifest_sha256,
                "content_sha256": asset.content_sha256,
                "constituent_files": copy.deepcopy(asset.constituent_files),
            }
        )
    document = {
        "profile_sha256": profile.content_sha256,
        "engine_release_sha256": engine_release.content_sha256,
        "assembly": assembly,
        "reference_assets": resolved_assets,
    }
    return ResolvedReferenceSelection(
        document=document,
        sha256=_canonical_sha256(document),
    )


def resolve_profile_configuration(
    *,
    profile: AnalysisProfileVersion,
    engine_release: EngineRelease,
    assembly: str,
    trusted_context: Mapping[str, Mapping[str, Any]],
    analyst_options: Mapping[str, Any],
) -> ResolvedProfileConfiguration:
    """Résout une configuration complète à partir de contrats déjà publiés."""
    if profile.status != AnalysisProfileVersion.Status.PUBLISHED:
        raise CatalogValidationError("Le profil n’est pas publié.")
    if engine_release.status != EngineRelease.Status.QUALIFIED:
        raise CatalogValidationError("La release moteur n’est pas qualifiée.")
    if assembly not in Study.Assembly.values:
        raise CatalogValidationError("L’assemblage demandé est inconnu.")
    if not ProfileEngineCompatibility.objects.filter(
        profile=profile,
        engine_release=engine_release,
        assembly=assembly,
    ).exists():
        raise CatalogValidationError(
            "Le profil et la release ne sont pas compatibles pour cet assemblage."
        )
    unexpected_sections = set(trusted_context) - TRUSTED_CONTEXT_SECTIONS
    if unexpected_sections:
        raise CatalogValidationError(
            "Le contexte résolu contient une section non autorisée."
        )

    document = copy.deepcopy(profile.base_configuration)
    for section, values in trusted_context.items():
        if not isinstance(values, Mapping):
            raise CatalogValidationError("Le contexte résolu est invalide.")
        document[section] = copy.deepcopy(dict(values))
    if document.get("project", {}).get("assembly") != assembly:
        raise CatalogValidationError(
            "L’assemblage du contexte ne correspond pas à la compatibilité choisie."
        )
    _apply_analyst_options(
        document=document,
        definitions=profile.analyst_parameter_definitions,
        options=analyst_options,
    )
    _validate_configuration_shape(document, profile=profile)
    return ResolvedProfileConfiguration(
        document=document,
        sha256=_canonical_sha256(document),
    )


def _validate_profile(profile: AnalysisProfileVersion) -> None:
    if not isinstance(profile.supported_assemblies, list) or not (
        profile.supported_assemblies
    ):
        raise CatalogValidationError("Déclarez au moins un assemblage compatible.")
    if len(profile.supported_assemblies) != len(set(profile.supported_assemblies)):
        raise CatalogValidationError("Un assemblage compatible est déclaré deux fois.")
    if set(profile.supported_assemblies) - set(Study.Assembly.values):
        raise CatalogValidationError("Un assemblage compatible est inconnu.")
    _validate_graph(profile.graph_definition)
    _validate_configuration_shape(profile.base_configuration, profile=profile)
    _validate_parameter_definitions(
        profile.analyst_parameter_definitions,
        profile.base_configuration,
    )


def _validate_graph(graph: object) -> None:
    if not isinstance(graph, dict) or set(graph) != {"stages"}:
        raise CatalogValidationError("Le graphe doit contenir uniquement les étapes.")
    stages = graph["stages"]
    if not isinstance(stages, list) or not stages:
        raise CatalogValidationError("Le graphe doit contenir au moins une étape.")
    required_keys = {"stage_id", "label", "position", "critical", "depends_on"}
    stage_ids: list[str] = []
    positions: list[int] = []
    dependencies: dict[str, list[str]] = {}
    for stage in stages:
        if not isinstance(stage, dict) or set(stage) != required_keys:
            raise CatalogValidationError("Une définition d’étape est invalide.")
        stage_id = stage["stage_id"]
        if not isinstance(stage_id, str) or not re.fullmatch(
            r"[A-Za-z0-9][A-Za-z0-9._-]*", stage_id
        ):
            raise CatalogValidationError("Un identifiant d’étape est invalide.")
        if not isinstance(stage["label"], str) or not stage["label"].strip():
            raise CatalogValidationError("Chaque étape doit avoir un libellé.")
        if (
            not isinstance(stage["position"], int)
            or isinstance(stage["position"], bool)
            or stage["position"] < 1
        ):
            raise CatalogValidationError("La position d’une étape est invalide.")
        if not isinstance(stage["critical"], bool):
            raise CatalogValidationError("La criticité d’une étape est invalide.")
        if not isinstance(stage["depends_on"], list) or not all(
            isinstance(item, str) for item in stage["depends_on"]
        ):
            raise CatalogValidationError("Les dépendances d’une étape sont invalides.")
        stage_ids.append(stage_id)
        positions.append(stage["position"])
        dependencies[stage_id] = stage["depends_on"]
    if len(stage_ids) != len(set(stage_ids)):
        raise CatalogValidationError("Le graphe contient une étape dupliquée.")
    if len(positions) != len(set(positions)):
        raise CatalogValidationError("Le graphe contient une position dupliquée.")
    known = set(stage_ids)
    for stage_id, stage_dependencies in dependencies.items():
        if stage_id in stage_dependencies:
            raise CatalogValidationError("Une étape ne peut pas dépendre d’elle-même.")
        if set(stage_dependencies) - known:
            raise CatalogValidationError("Le graphe contient une dépendance absente.")
    _assert_acyclic(dependencies)


def _assert_acyclic(dependencies: Mapping[str, list[str]]) -> None:
    pending = {stage_id: set(items) for stage_id, items in dependencies.items()}
    resolved: set[str] = set()
    while pending:
        ready = {stage_id for stage_id, items in pending.items() if items <= resolved}
        if not ready:
            raise CatalogValidationError("Le graphe d’étapes contient un cycle.")
        resolved.update(ready)
        for stage_id in ready:
            pending.pop(stage_id)


def _validate_configuration_shape(
    document: object, *, profile: AnalysisProfileVersion
) -> None:
    if not isinstance(document, dict) or set(document) != CONFIGURATION_SECTIONS:
        raise CatalogValidationError(
            "La configuration doit contenir exactement les sections publiques requises."
        )
    if document["schema_version"] != profile.configuration_schema_version:
        raise CatalogValidationError(
            "La version du schéma ne correspond pas à celle du profil."
        )
    for section in ("project", "target", "inputs", "tools", "policies", "stages"):
        if not isinstance(document[section], dict):
            raise CatalogValidationError(f"La section {section} doit être un objet.")
    if document["policies"].get("allow_clinical_genotype_inference") is not False:
        raise CatalogValidationError(
            "L’inférence clinique du génotype doit rester interdite."
        )
    if document["policies"].get("overwrite_inputs") is not False:
        raise CatalogValidationError("L’écrasement des entrées doit rester interdit.")
    graph_stage_ids = {
        stage["stage_id"] for stage in profile.graph_definition.get("stages", [])
    }
    if set(document["stages"]) != graph_stage_ids:
        raise CatalogValidationError(
            "Les étapes de la configuration ne correspondent pas au graphe publié."
        )
    enabled_stages = {
        stage_id
        for stage_id, value in document["stages"].items()
        if isinstance(value, dict) and value.get("enabled") is True
    }
    for stage_id, value in document["stages"].items():
        if not isinstance(value, dict) or set(value) != {"enabled", "parameters"}:
            raise CatalogValidationError(
                f"La configuration de l’étape {stage_id} est invalide."
            )
        if not isinstance(value["enabled"], bool) or not isinstance(
            value["parameters"], dict
        ):
            raise CatalogValidationError(
                f"La configuration de l’étape {stage_id} est invalide."
            )
    for stage in profile.graph_definition.get("stages", []):
        if stage["stage_id"] not in enabled_stages:
            continue
        if set(stage["depends_on"]) - enabled_stages:
            raise CatalogValidationError(
                "Une étape active dépend d’une étape désactivée."
            )


def _validate_parameter_definitions(
    definitions: object, base_configuration: Mapping[str, Any]
) -> None:
    if not isinstance(definitions, list):
        raise CatalogValidationError(
            "Les paramètres analyste doivent être une liste explicite."
        )
    paths: list[str] = []
    for definition in definitions:
        if not isinstance(definition, dict) or set(definition) - (
            PARAMETER_DEFINITION_KEYS
        ):
            raise CatalogValidationError("Une définition de paramètre est invalide.")
        required = {"path", "label", "type", "required"}
        if not required <= set(definition):
            raise CatalogValidationError("Une définition de paramètre est incomplète.")
        match = PARAMETER_PATH_PATTERN.fullmatch(str(definition["path"]))
        if match is None:
            raise CatalogValidationError(
                "Un paramètre analyste sort de la zone paramètres des étapes."
            )
        if definition["type"] not in {
            "string",
            "integer",
            "number",
            "boolean",
            "choice",
        }:
            raise CatalogValidationError("Le type d’un paramètre est inconnu.")
        if not isinstance(definition["required"], bool):
            raise CatalogValidationError("La propriété required doit être booléenne.")
        stage_id, parameter_name = match.groups()
        try:
            base_configuration["stages"][stage_id]["parameters"][parameter_name]
        except (KeyError, TypeError) as error:
            raise CatalogValidationError(
                "Un paramètre analyste n’existe pas dans la configuration de base."
            ) from error
        paths.append(definition["path"])
    if len(paths) != len(set(paths)):
        raise CatalogValidationError("Un paramètre analyste est déclaré deux fois.")


def _apply_analyst_options(
    *,
    document: dict[str, Any],
    definitions: object,
    options: Mapping[str, Any],
) -> None:
    _validate_parameter_definitions(definitions, document)
    indexed = {definition["path"]: definition for definition in definitions}
    if set(options) - set(indexed):
        raise CatalogValidationError("Un paramètre analyste n’est pas autorisé.")
    for path, definition in indexed.items():
        if path not in options:
            if definition["required"]:
                raise CatalogValidationError("Un paramètre analyste requis est absent.")
            continue
        value = options[path]
        _validate_parameter_value(value=value, definition=definition)
        match = PARAMETER_PATH_PATTERN.fullmatch(path)
        assert match is not None
        stage_id, parameter_name = match.groups()
        document["stages"][stage_id]["parameters"][parameter_name] = value


def _validate_parameter_value(*, value: Any, definition: Mapping[str, Any]) -> None:
    parameter_type = definition["type"]
    valid = {
        "string": isinstance(value, str),
        "integer": isinstance(value, int) and not isinstance(value, bool),
        "number": isinstance(value, (int, float)) and not isinstance(value, bool),
        "boolean": isinstance(value, bool),
        "choice": value in definition.get("choices", []),
    }[parameter_type]
    if not valid:
        raise CatalogValidationError("La valeur d’un paramètre analyste est invalide.")
    if parameter_type in {"integer", "number"}:
        if "minimum" in definition and value < definition["minimum"]:
            raise CatalogValidationError("Un paramètre est inférieur à sa borne.")
        if "maximum" in definition and value > definition["maximum"]:
            raise CatalogValidationError("Un paramètre est supérieur à sa borne.")
    if parameter_type == "string":
        if "minimum" in definition and len(value) < definition["minimum"]:
            raise CatalogValidationError("Un paramètre texte est trop court.")
        if "maximum" in definition and len(value) > definition["maximum"]:
            raise CatalogValidationError("Un paramètre texte est trop long.")


def _profile_payload(profile: AnalysisProfileVersion) -> dict[str, Any]:
    return {
        "code": profile.code,
        "version": profile.version,
        "configuration_schema_version": profile.configuration_schema_version,
        "supported_assemblies": profile.supported_assemblies,
        "graph_definition": profile.graph_definition,
        "base_configuration": profile.base_configuration,
        "analyst_parameter_definitions": profile.analyst_parameter_definitions,
    }


def _release_payload(engine_release: EngineRelease) -> dict[str, Any]:
    compatibilities = list(
        engine_release.profile_compatibilities.order_by(
            "profile__code", "profile__version", "assembly"
        ).values_list("profile__content_sha256", "assembly")
    )
    return {
        "release_id": engine_release.release_id,
        "package_name": engine_release.package_name,
        "package_version": engine_release.package_version,
        "source_revision": engine_release.source_revision,
        "scientific_image_digest": engine_release.scientific_image_digest,
        "configuration_schema_version": (engine_release.configuration_schema_version),
        "public_schemas_sha256": engine_release.public_schemas_sha256,
        "adapter_version": engine_release.adapter_version,
        "external_tools": engine_release.external_tools,
        "compatibilities": compatibilities,
    }


def _validate_release(engine_release: EngineRelease) -> None:
    if not re.fullmatch(r"[0-9a-f]{40,64}", engine_release.source_revision):
        raise CatalogValidationError(
            "La révision source doit être une empreinte Git complète."
        )
    if not isinstance(engine_release.external_tools, dict):
        raise CatalogValidationError("L’inventaire des outils doit être un objet.")
    if not engine_release.external_tools:
        raise CatalogValidationError("L’inventaire des outils ne peut pas être vide.")
    if not all(
        isinstance(name, str) and isinstance(version, str) and version
        for name, version in engine_release.external_tools.items()
    ):
        raise CatalogValidationError("L’inventaire des outils est invalide.")


def _validate_reference_asset(reference_asset: ReferenceAssetVersion) -> None:
    text_fields = {
        "provider": reference_asset.provider,
        "license_name": reference_asset.license_name,
        "terms_summary": reference_asset.terms_summary,
    }
    if any(not value.strip() for value in text_fields.values()):
        raise CatalogValidationError(
            "Le fournisseur, la licence et les conditions sont obligatoires."
        )
    if (
        not isinstance(reference_asset.population_scope, list)
        or not reference_asset.population_scope
        or not all(
            isinstance(item, str) and item.strip()
            for item in reference_asset.population_scope
        )
    ):
        raise CatalogValidationError("Les populations doivent former une liste.")
    if len(reference_asset.population_scope) != len(
        set(reference_asset.population_scope)
    ):
        raise CatalogValidationError("Une population est déclarée deux fois.")
    if (
        reference_asset.usage != ReferenceAssetVersion.Usage.GENETIC_MAP
        and reference_asset.sample_count < 1
    ):
        raise CatalogValidationError(
            "Un panel de référence doit décrire au moins un échantillon."
        )
    files = reference_asset.constituent_files
    if not _is_stable_identifier(reference_asset.location_key):
        raise CatalogValidationError(
            "L’emplacement de la référence doit être un identifiant logique."
        )
    if not isinstance(files, list) or not files:
        raise CatalogValidationError(
            "Déclarez au moins un fichier constitutif empreinté."
        )
    required_keys = {"name", "media_type", "size_bytes", "sha256", "location_key"}
    names: list[str] = []
    locations: list[str] = []
    for item in files:
        if not isinstance(item, dict) or set(item) != required_keys:
            raise CatalogValidationError("Un fichier constitutif est invalide.")
        if not _is_stable_identifier(item["name"]):
            raise CatalogValidationError(
                "Le nom d’un fichier constitutif contient un chemin interdit."
            )
        if not _is_stable_identifier(item["location_key"]):
            raise CatalogValidationError(
                "L’emplacement d’un fichier doit être un identifiant logique."
            )
        if not isinstance(item["media_type"], str) or not item["media_type"].strip():
            raise CatalogValidationError("Le type média d’un fichier est obligatoire.")
        if (
            not isinstance(item["size_bytes"], int)
            or isinstance(item["size_bytes"], bool)
            or item["size_bytes"] < 1
        ):
            raise CatalogValidationError("La taille d’un fichier doit être positive.")
        if not isinstance(item["sha256"], str) or not re.fullmatch(
            r"[0-9a-f]{64}", item["sha256"]
        ):
            raise CatalogValidationError("Le SHA-256 d’un fichier est invalide.")
        names.append(item["name"])
        locations.append(item["location_key"])
    if len(names) != len(set(names)) or len(locations) != len(set(locations)):
        raise CatalogValidationError(
            "Un fichier constitutif ou un emplacement logique est dupliqué."
        )


def _is_stable_identifier(value: object) -> bool:
    return (
        isinstance(value, str)
        and ".." not in value
        and bool(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", value))
    )


def _reference_manifest_payload(
    reference_asset: ReferenceAssetVersion,
) -> dict[str, Any]:
    return {
        "code": reference_asset.code,
        "version": reference_asset.version,
        "name": reference_asset.name,
        "description": reference_asset.description,
        "usage": reference_asset.usage,
        "assembly": reference_asset.assembly,
        "provider": reference_asset.provider,
        "population_scope": reference_asset.population_scope,
        "sample_set_version": reference_asset.sample_set_version,
        "sample_count": reference_asset.sample_count,
        "constituent_files": reference_asset.constituent_files,
        "location_key": reference_asset.location_key,
        "license_name": reference_asset.license_name,
        "terms_summary": reference_asset.terms_summary,
    }


def _reference_publication_payload(
    reference_asset: ReferenceAssetVersion,
    compatibilities: Iterable[ReferenceAssetCompatibility],
) -> dict[str, Any]:
    matrix = sorted(
        (
            {
                "profile_sha256": (
                    item.profile_engine_compatibility.profile.content_sha256
                ),
                "engine_release_sha256": (
                    item.profile_engine_compatibility.engine_release.content_sha256
                ),
                "assembly": item.profile_engine_compatibility.assembly,
            }
            for item in compatibilities
        ),
        key=lambda item: (
            item["profile_sha256"],
            item["engine_release_sha256"],
            item["assembly"],
        ),
    )
    return {
        "manifest_sha256": reference_asset.manifest_sha256,
        "compatibilities": matrix,
    }


def _canonical_sha256(document: object) -> str:
    payload = json.dumps(
        document,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _audit(*, actor: User, action: str, target: object) -> None:
    AuditEvent.objects.create(
        organization=None,
        actor=actor,
        action=action,
        target_type=target.__class__.__name__,
        target_id=str(target.public_id),
    )
