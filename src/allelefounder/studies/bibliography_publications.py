"""Contrats communs des catalogues bibliographiques publics."""

from __future__ import annotations

import html
import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher

SOURCE_EUROPE_PMC = "EUROPE_PMC"
SOURCE_PUBMED = "PUBMED"

_HTML_TAG = re.compile(r"<[^>]+>")
_SEARCH_WORD = re.compile(r"[^\W_]+", re.UNICODE)
_GENERIC_SYNDROME_WORDS = frozenset(
    {
        "de",
        "des",
        "disease",
        "disorder",
        "du",
        "forme",
        "la",
        "le",
        "maladie",
        "syndrome",
        "type",
    }
)
_ROMAN_SUBTYPE = re.compile(r"^[ivxlcdm]+$")


@dataclass(frozen=True)
class OpenAccessPublication:
    """Métadonnées publiques minimales nécessaires à la vérification humaine."""

    pmid: str
    pmcid: str
    doi: str
    title: str
    authors: str
    publication_year: int
    abstract: str
    is_retracted: bool
    discovery_sources: tuple[str, ...] = (SOURCE_EUROPE_PMC,)

    @property
    def full_text_url(self) -> str:
        """Pointe vers l’archive publique commune aux deux catalogues."""
        return f"https://pmc.ncbi.nlm.nih.gov/articles/{self.pmcid}/"


def plain_text(value: object, *, maximum: int) -> str:
    """Normalise un fragment public sans conserver de balisage distant."""
    unescaped = html.unescape(str(value or ""))
    without_tags = _HTML_TAG.sub("", unescaped)
    return " ".join(without_tags.split())[:maximum]


def publication_matches_syndrome(
    publication: OpenAccessPublication,
    *,
    syndrome_name: str,
) -> bool:
    """Exige les termes distinctifs sans imposer le libellé de sous-type."""
    expected_words = distinctive_syndrome_words(syndrome_name)
    publication_words = normalized_words(f"{publication.title} {publication.abstract}")
    if not expected_words:
        return False
    acronym = syndrome_acronym(syndrome_name)
    return (bool(acronym) and acronym in publication_words) or all(
        _has_matching_word(expected, publication_words) for expected in expected_words
    )


def publication_matches_clinical_target(
    publication: OpenAccessPublication,
    *,
    syndrome_name: str,
    gene_symbol: str,
) -> bool:
    """Retient une notice qui correspond à au moins un critère renseigné."""
    syndrome_name = syndrome_name.strip()
    gene_symbol = gene_symbol.strip()
    syndrome_matches = bool(syndrome_name) and publication_matches_syndrome(
        publication,
        syndrome_name=syndrome_name,
    )
    publication_words = normalized_words(f"{publication.title} {publication.abstract}")
    gene_words = normalized_words(gene_symbol)
    gene_matches = bool(gene_words) and all(
        word in publication_words for word in gene_words
    )
    return syndrome_matches or gene_matches


def distinctive_syndrome_words(value: str) -> tuple[str, ...]:
    """Retire les qualificatifs génériques et les numéros de sous-type."""
    words = normalized_words(value)
    distinctive = tuple(
        word
        for word in words
        if word not in _GENERIC_SYNDROME_WORDS
        and not word.isdigit()
        and not _ROMAN_SUBTYPE.fullmatch(word)
    )
    return distinctive or words


def syndrome_search_phrase(value: str) -> str:
    """Produit le libellé public minimal envoyé aux catalogues."""
    return " ".join(distinctive_syndrome_words(value)[:12])


def syndrome_acronym(value: str) -> str:
    """Reconstruit l’acronyme usuel à partir des mots distinctifs."""
    distinctive = distinctive_syndrome_words(value)
    if len(distinctive) < 2:
        return ""
    suffix = "s" if "syndrome" in normalized_words(value) else ""
    return "".join(word[0] for word in distinctive) + suffix


def normalized_words(value: str) -> tuple[str, ...]:
    """Produit des mots comparables sans dépendre des accents ou tirets."""
    normalized = unicodedata.normalize("NFKD", value)
    ascii_value = normalized.encode("ascii", "ignore").decode("ascii").lower()
    return tuple(_SEARCH_WORD.findall(ascii_value)[:200])


def _has_matching_word(expected: str, candidates: tuple[str, ...]) -> bool:
    if expected in candidates:
        return True
    if len(expected) < 5:
        return False
    return any(
        SequenceMatcher(None, expected, candidate).ratio() >= 0.84
        for candidate in candidates
    )
