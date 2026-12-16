"""Lecture bornée des textes intégraux ouverts depuis l'API BioC de PMC."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from django.conf import settings

BIOC_PMC_URL = (
    "https://www.ncbi.nlm.nih.gov/research/bionlp/RESTful/pmcoa.cgi/"
    "BioC_json/{pmcid}/unicode"
)
MAX_FULL_TEXT_BYTES = 5_000_000
MAX_SECTION_CHARACTERS = 600_000
EXCLUDED_SECTION_NAMES = frozenset(
    {
        "acknowledgments",
        "acknowledgements",
        "author contributions",
        "conflict of interest",
        "funding",
        "references",
        "supplementary material",
    }
)


class PMCFullTextError(Exception):
    """Échec de récupération sans exposer de contenu distant."""


@dataclass(frozen=True)
class FullTextSection:
    """Section scientifique normalisée d'un article public."""

    name: str
    text: str


@dataclass(frozen=True)
class PMCFullText:
    """Texte intégral public borné et traçable."""

    pmcid: str
    license_name: str
    sections: tuple[FullTextSection, ...]
    content_sha256: str
    word_count: int


def fetch_pmc_full_text(pmcid: str) -> PMCFullText:
    """Télécharge un article PMC par une URL officielle et fixe."""
    normalized_pmcid = pmcid.strip().upper()
    if not normalized_pmcid.startswith("PMC") or not normalized_pmcid[3:].isdigit():
        raise PMCFullTextError("Le PMCID de la publication est invalide.")
    request = Request(
        BIOC_PMC_URL.format(pmcid=normalized_pmcid),
        headers={"Accept": "application/json", "User-Agent": "AlleleFounder-Web/1.0"},
        method="GET",
    )
    try:
        with urlopen(  # noqa: S310 - URL HTTPS fixe et identifiant validé.
            request,
            timeout=settings.PMC_FULL_TEXT_TIMEOUT_SECONDS,
        ) as response:
            raw = response.read(MAX_FULL_TEXT_BYTES + 1)
    except HTTPError as error:
        if error.code == 404:
            raise PMCFullTextError(
                "Le texte intégral structuré n’est pas disponible pour cette "
                "publication."
            ) from error
        raise PMCFullTextError(
            "Le service de texte intégral PMC est temporairement indisponible."
        ) from error
    except (URLError, TimeoutError, OSError) as error:
        raise PMCFullTextError(
            "Le service de texte intégral PMC est temporairement indisponible."
        ) from error
    if len(raw) > MAX_FULL_TEXT_BYTES:
        raise PMCFullTextError("Le texte intégral dépasse la taille autorisée.")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise PMCFullTextError(
            "La réponse de texte intégral PMC est invalide."
        ) from error
    return _parse_bioc_payload(normalized_pmcid, payload)


def _parse_bioc_payload(pmcid: str, payload: object) -> PMCFullText:
    documents = _documents_from_payload(payload)
    sections: list[FullTextSection] = []
    license_name = ""
    for document in documents:
        document_infons = document.get("infons", {})
        if isinstance(document_infons, dict) and not license_name:
            license_name = _first_string(
                document_infons,
                ("license", "license_type", "copyright"),
            )
        passages = document.get("passages", [])
        if not isinstance(passages, list):
            continue
        for passage in passages:
            if not isinstance(passage, dict):
                continue
            infons = passage.get("infons", {})
            section_name = _section_name(infons)
            if section_name.casefold() in EXCLUDED_SECTION_NAMES:
                continue
            text = " ".join(str(passage.get("text", "")).split())
            if not text:
                continue
            if len(text) > MAX_SECTION_CHARACTERS:
                raise PMCFullTextError(
                    "Une section du texte intégral dépasse la taille autorisée."
                )
            sections.append(
                FullTextSection(
                    name=section_name,
                    text=text,
                )
            )
    if not sections:
        raise PMCFullTextError(
            "Le texte intégral PMC ne contient aucune section lisible."
        )
    normalized = "\n".join(f"{section.name}\n{section.text}" for section in sections)
    return PMCFullText(
        pmcid=pmcid,
        license_name=license_name[:240],
        sections=tuple(sections),
        content_sha256=hashlib.sha256(normalized.encode("utf-8")).hexdigest(),
        word_count=len(normalized.split()),
    )


def _documents_from_payload(payload: object) -> list[dict[str, object]]:
    if isinstance(payload, list):
        documents: list[dict[str, object]] = []
        for item in payload:
            documents.extend(_documents_from_payload(item))
        return documents
    if not isinstance(payload, dict):
        return []
    nested_documents = payload.get("documents")
    if isinstance(nested_documents, list):
        collection_infons = payload.get("infons", {})
        documents = []
        for item in nested_documents:
            if not isinstance(item, dict):
                continue
            document = dict(item)
            document_infons = document.get("infons", {})
            if isinstance(collection_infons, dict) and isinstance(
                document_infons, dict
            ):
                document["infons"] = {**collection_infons, **document_infons}
            documents.append(document)
        return documents
    collection = payload.get("collection")
    if isinstance(collection, list):
        return _documents_from_payload(collection)
    return [payload] if isinstance(payload.get("passages"), list) else []


def _section_name(infons: object) -> str:
    if not isinstance(infons, dict):
        return "Corps de l’article"
    return _first_string(infons, ("section", "section_type", "type")) or (
        "Corps de l’article"
    )


def _first_string(values: dict[object, object], keys: tuple[str, ...]) -> str:
    for key in keys:
        value = values.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""
