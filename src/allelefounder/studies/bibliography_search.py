"""Orchestration parallèle des catalogues bibliographiques publics."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace

from .bibliography_publications import OpenAccessPublication
from .europe_pmc import EuropePMCError
from .europe_pmc import search_open_access_publications as search_europe_pmc
from .pubmed import PubMedError
from .pubmed import search_open_access_publications as search_pubmed


class BibliographySearchError(Exception):
    """Signale que les deux catalogues publics sont indisponibles."""


@dataclass(frozen=True)
class BibliographySearchResult:
    """Résultat fusionné et diagnostics sûrs des catalogues indisponibles."""

    publications: tuple[OpenAccessPublication, ...]
    safe_diagnostic: str = ""


def search_bibliography_sources(
    *,
    syndrome_name: str,
    gene_symbol: str,
) -> BibliographySearchResult:
    """Interroge Europe PMC et PubMed au même niveau, puis déduplique."""
    if not syndrome_name.strip() and not gene_symbol.strip():
        raise ValueError("Un syndrome, une maladie ou un gène est requis.")
    searches = (
        ("Europe PMC", search_europe_pmc),
        ("PubMed", search_pubmed),
    )
    publications: list[OpenAccessPublication] = []
    failures: list[str] = []
    with ThreadPoolExecutor(max_workers=len(searches)) as executor:
        pending = {
            name: executor.submit(
                search,
                syndrome_name=syndrome_name,
                gene_symbol=gene_symbol,
            )
            for name, search in searches
        }
        for name, future in pending.items():
            try:
                publications.extend(future.result())
            except (EuropePMCError, PubMedError):
                failures.append(name)

    if len(failures) == len(searches):
        raise BibliographySearchError(
            "Les recherches Europe PMC et PubMed sont temporairement indisponibles."
        )
    diagnostic = ""
    if failures:
        diagnostic = f"Source temporairement indisponible : {failures[0]}."
    return BibliographySearchResult(
        publications=_merge_publications(publications),
        safe_diagnostic=diagnostic,
    )


def _merge_publications(
    publications: list[OpenAccessPublication],
) -> tuple[OpenAccessPublication, ...]:
    merged: dict[str, OpenAccessPublication] = {}
    for publication in publications:
        key = publication.pmcid or publication.pmid or publication.doi.lower()
        existing = merged.get(key)
        if existing is None:
            merged[key] = publication
            continue
        sources = tuple(
            dict.fromkeys(existing.discovery_sources + publication.discovery_sources)
        )
        richer = (
            publication
            if len(publication.abstract) > len(existing.abstract)
            else existing
        )
        merged[key] = replace(
            richer,
            doi=richer.doi or existing.doi or publication.doi,
            is_retracted=existing.is_retracted or publication.is_retracted,
            discovery_sources=sources,
        )
    return tuple(merged.values())
