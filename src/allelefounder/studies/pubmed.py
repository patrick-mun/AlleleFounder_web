"""Adaptateur borné de recherche PubMed via les E-utilities officielles."""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from xml.etree import ElementTree

from django.conf import settings

from .bibliography_publications import (
    SOURCE_PUBMED,
    OpenAccessPublication,
    plain_text,
    publication_matches_clinical_target,
    syndrome_search_phrase,
)

PUBMED_ESEARCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
PUBMED_EFETCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
MAX_SEARCH_RESPONSE_BYTES = 500_000
MAX_FETCH_RESPONSE_BYTES = 4_000_000
_PMC_ID = re.compile(r"^PMC[0-9]+$")
_PMID = re.compile(r"^[0-9]+$")
_YEAR = re.compile(r"(?:18|19|20)[0-9]{2}")


class PubMedError(Exception):
    """Erreur distante présentable uniquement sous forme de diagnostic sûr."""


def search_open_access_publications(
    *, syndrome_name: str, gene_symbol: str
) -> tuple[OpenAccessPublication, ...]:
    """Recherche dans PubMed puis récupère les notices XML correspondantes."""
    try:
        pmids = _search_pmids(gene_symbol, syndrome_name)
        if not pmids:
            return ()
        payload = _fetch_publications(pmids)
        root = ElementTree.fromstring(payload)
    except (
        HTTPError,
        URLError,
        TimeoutError,
        OSError,
        ValueError,
        ElementTree.ParseError,
    ) as error:
        raise PubMedError(
            "La recherche PubMed est temporairement indisponible."
        ) from error

    return tuple(
        publication
        for article in root.findall("./PubmedArticle")
        if (publication := _parse_publication(article)) is not None
        and publication_matches_clinical_target(
            publication,
            syndrome_name=syndrome_name,
            gene_symbol=gene_symbol,
        )
    )


def _search_pmids(gene_symbol: str, syndrome_name: str) -> tuple[str, ...]:
    target_queries: list[str] = []
    if gene_term := _query_term(gene_symbol):
        target_queries.append(f'"{gene_term}"[Title/Abstract]')
    if syndrome_term := _query_term(syndrome_search_phrase(syndrome_name)):
        target_queries.append(f'"{syndrome_term}"[Title/Abstract]')
    if not target_queries:
        raise ValueError("Un syndrome, une maladie ou un gène est requis.")
    query = (
        f"({' OR '.join(target_queries)}) AND free full text[sb] AND hasabstract[text]"
    )
    parameters = {
        "db": "pubmed",
        "term": query,
        "retmax": settings.PUBMED_PAGE_SIZE,
        "sort": "relevance",
        "retmode": "json",
        **_identity_parameters(),
    }
    payload = _request_bytes(
        PUBMED_ESEARCH_URL,
        parameters,
        maximum=MAX_SEARCH_RESPONSE_BYTES,
    )
    decoded = json.loads(payload.decode("utf-8"))
    if not isinstance(decoded, dict):
        raise ValueError("Réponse PubMed inattendue.")
    search_result = decoded.get("esearchresult", {})
    if not isinstance(search_result, dict):
        raise ValueError("Réponse PubMed inattendue.")
    raw_ids = search_result.get("idlist", [])
    if not isinstance(raw_ids, list):
        raise ValueError("Réponse PubMed inattendue.")
    return tuple(str(pmid) for pmid in raw_ids if _PMID.fullmatch(str(pmid)))


def _fetch_publications(pmids: tuple[str, ...]) -> bytes:
    return _request_bytes(
        PUBMED_EFETCH_URL,
        {
            "db": "pubmed",
            "id": ",".join(pmids),
            "retmode": "xml",
            **_identity_parameters(),
        },
        maximum=MAX_FETCH_RESPONSE_BYTES,
    )


def _request_bytes(url: str, parameters: dict[str, object], *, maximum: int) -> bytes:
    request = Request(
        f"{url}?{urlencode(parameters)}",
        headers={
            "Accept": "application/json, application/xml",
            "User-Agent": "AlleleFounder-Web/1.0",
        },
        method="GET",
    )
    with urlopen(  # noqa: S310 - URL HTTPS fixe, paramètres encodés.
        request,
        timeout=settings.PUBMED_TIMEOUT_SECONDS,
    ) as response:
        payload = response.read(maximum + 1)
    if len(payload) > maximum:
        raise ValueError("Réponse PubMed trop volumineuse.")
    return payload


def _identity_parameters() -> dict[str, str]:
    parameters = {"tool": settings.PUBMED_TOOL}
    if settings.PUBMED_CONTACT_EMAIL:
        parameters["email"] = settings.PUBMED_CONTACT_EMAIL
    return parameters


def _parse_publication(article: ElementTree.Element) -> OpenAccessPublication | None:
    pmid = _element_text(article.find("./MedlineCitation/PMID"), maximum=16)
    identifiers = {
        identifier.attrib.get("IdType", "").lower(): _element_text(
            identifier,
            maximum=255,
        )
        for identifier in article.findall("./PubmedData/ArticleIdList/ArticleId")
    }
    pmcid = identifiers.get("pmc", "").upper()
    if not _PMID.fullmatch(pmid) or not _PMC_ID.fullmatch(pmcid):
        return None

    title = _element_text(
        article.find("./MedlineCitation/Article/ArticleTitle"),
        maximum=500,
    )
    authors = _authors(article)
    publication_year = _publication_year(article)
    if not title or not authors or publication_year is None:
        return None
    publication_types = " ".join(
        _element_text(item, maximum=120)
        for item in article.findall(
            "./MedlineCitation/Article/PublicationTypeList/PublicationType"
        )
    ).lower()
    is_retracted = "retract" in f"{publication_types} {title.lower()}"
    return OpenAccessPublication(
        pmid=pmid,
        pmcid=pmcid,
        doi=identifiers.get("doi", ""),
        title=title,
        authors=authors,
        publication_year=publication_year,
        abstract=_abstract(article),
        is_retracted=is_retracted,
        discovery_sources=(SOURCE_PUBMED,),
    )


def _authors(article: ElementTree.Element) -> str:
    values: list[str] = []
    for author in article.findall("./MedlineCitation/Article/AuthorList/Author"):
        collective = _element_text(author.find("CollectiveName"), maximum=240)
        if collective:
            values.append(collective)
            continue
        last_name = _element_text(author.find("LastName"), maximum=120)
        initials = _element_text(author.find("Initials"), maximum=40)
        name = " ".join(part for part in (last_name, initials) if part)
        if name:
            values.append(name)
    return plain_text(", ".join(values), maximum=1000)


def _abstract(article: ElementTree.Element) -> str:
    parts = [
        _element_text(item, maximum=12000)
        for item in article.findall("./MedlineCitation/Article/Abstract/AbstractText")
    ]
    return plain_text(" ".join(filter(None, parts)), maximum=12000)


def _publication_year(article: ElementTree.Element) -> int | None:
    candidates = (
        article.find("./MedlineCitation/Article/Journal/JournalIssue/PubDate/Year"),
        article.find("./MedlineCitation/Article/ArticleDate/Year"),
        article.find("./MedlineCitation/DateCompleted/Year"),
        article.find(
            "./MedlineCitation/Article/Journal/JournalIssue/PubDate/MedlineDate"
        ),
    )
    current_year = datetime.now(tz=UTC).year + 1
    for candidate in candidates:
        match = _YEAR.search(_element_text(candidate, maximum=80))
        if match and 1800 <= (year := int(match.group())) <= current_year:
            return year
    return None


def _element_text(element: ElementTree.Element | None, *, maximum: int) -> str:
    if element is None:
        return ""
    return plain_text("".join(element.itertext()), maximum=maximum)


def _query_term(value: str) -> str:
    return " ".join(value.replace('"', " ").replace("\\", " ").split())[:240]
