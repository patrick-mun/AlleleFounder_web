"""Adaptateur borné de recherche des publications ouvertes Europe PMC."""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.conf import settings

from .bibliography_publications import (
    SOURCE_EUROPE_PMC,
    OpenAccessPublication,
    plain_text,
    publication_matches_clinical_target,
    syndrome_search_phrase,
)

EUROPE_PMC_SEARCH_URL = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
MAX_RESPONSE_BYTES = 2_000_000
_PMC_ID = re.compile(r"^PMC[0-9]+$")
_PMID = re.compile(r"^[0-9]+$")


class EuropePMCError(Exception):
    """Erreur distante présentable uniquement sous forme de diagnostic sûr."""


def search_open_access_publications(
    *, syndrome_name: str, gene_symbol: str
) -> tuple[OpenAccessPublication, ...]:
    """Recherche un corpus public sans envoyer de donnée individuelle."""
    target_queries: list[str] = []
    if gene_term := _query_term(gene_symbol):
        target_queries.append(
            f'(TITLE_ABS:"{gene_term}" OR GENE_PROTEIN:"{gene_term}")'
        )
    if syndrome_term := _query_term(syndrome_search_phrase(syndrome_name)):
        target_queries.append(f'TITLE_ABS:"{syndrome_term}"')
    if not target_queries:
        raise ValueError("Un syndrome, une maladie ou un gène est requis.")
    query = (
        f"({' OR '.join(target_queries)}) "
        "AND OPEN_ACCESS:Y AND HAS_PDF:Y AND HAS_ABSTRACT:Y"
    )
    query_string = urlencode(
        {
            "query": query,
            "format": "json",
            "resultType": "core",
            "pageSize": settings.EUROPE_PMC_PAGE_SIZE,
        }
    )
    request = Request(
        f"{EUROPE_PMC_SEARCH_URL}?{query_string}",
        headers={"Accept": "application/json", "User-Agent": "AlleleFounder-Web/1.0"},
        method="GET",
    )
    try:
        with urlopen(  # noqa: S310 - URL HTTPS fixe, paramètres encodés.
            request,
            timeout=settings.EUROPE_PMC_TIMEOUT_SECONDS,
        ) as response:
            payload = _read_json(response)
    except (HTTPError, URLError, TimeoutError, OSError, ValueError) as error:
        raise EuropePMCError(
            "La recherche Europe PMC est temporairement indisponible."
        ) from error

    raw_results = payload.get("resultList", {}).get("result", [])
    if not isinstance(raw_results, list):
        raise EuropePMCError("La réponse Europe PMC est invalide.")
    publications = tuple(
        publication
        for result in raw_results
        if isinstance(result, dict)
        and (publication := _parse_publication(result)) is not None
        and publication_matches_clinical_target(
            publication,
            syndrome_name=syndrome_name,
            gene_symbol=gene_symbol,
        )
    )
    return publications


def _read_json(response) -> dict[str, object]:
    raw = response.read(MAX_RESPONSE_BYTES + 1)
    if len(raw) > MAX_RESPONSE_BYTES:
        raise ValueError("Réponse Europe PMC trop volumineuse.")
    payload = json.loads(raw.decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("Réponse Europe PMC inattendue.")
    return payload


def _parse_publication(result: dict[str, object]) -> OpenAccessPublication | None:
    pmid = str(result.get("pmid", "")).strip()
    pmcid = str(result.get("pmcid", "")).strip().upper()
    if (
        not _PMID.fullmatch(pmid)
        or not _PMC_ID.fullmatch(pmcid)
        or result.get("isOpenAccess") != "Y"
    ):
        return None
    try:
        publication_year = int(str(result.get("pubYear", "")))
    except ValueError:
        return None
    if not 1800 <= publication_year <= datetime.now(tz=UTC).year + 1:
        return None
    title = plain_text(result.get("title", ""), maximum=500)
    authors = plain_text(result.get("authorString", ""), maximum=1000)
    if not title or not authors:
        return None
    publication_types = str(result.get("pubType", "")).lower()
    is_retracted = result.get("isRetracted") == "Y" or "retract" in (
        publication_types + title.lower()
    )
    return OpenAccessPublication(
        pmid=pmid,
        pmcid=pmcid,
        doi=plain_text(result.get("doi", ""), maximum=255),
        title=title,
        authors=authors,
        publication_year=publication_year,
        abstract=plain_text(result.get("abstractText", ""), maximum=12000),
        is_retracted=is_retracted,
        discovery_sources=(SOURCE_EUROPE_PMC,),
    )


def _query_term(value: str) -> str:
    return " ".join(value.replace('"', " ").replace("\\", " ").split())[:240]
