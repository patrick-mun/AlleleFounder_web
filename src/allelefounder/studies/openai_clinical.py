"""Génération bornée d'un brouillon clinique depuis un corpus vérifié."""

from __future__ import annotations

import json
from dataclasses import dataclass
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from django.conf import settings

from .clinical_text import (
    CLINICAL_DESCRIPTION_MAX_CHARACTERS,
    CLINICAL_DESCRIPTION_MAX_WORDS,
    CLINICAL_DESCRIPTION_MIN_WORDS,
    clinical_description_word_count,
)

OPENAI_RESPONSES_URL = "https://api.openai.com/v1/responses"
MAX_RESPONSE_BYTES = 1_000_000
MAX_ERROR_RESPONSE_BYTES = 65_536


class OpenAIClinicalError(Exception):
    """Échec distant sans corps de réponse ni secret dans le diagnostic."""


@dataclass(frozen=True)
class SourceExcerpt:
    pmcid: str
    title: str
    abstract: str


@dataclass(frozen=True)
class DraftClaim:
    pmcid: str
    claim: str


@dataclass(frozen=True)
class ClinicalDraft:
    description: str
    claims: tuple[DraftClaim, ...]


CLINICAL_DRAFT_SCHEMA = {
    "type": "object",
    "properties": {
        "clinical_description": {"type": "string"},
        "source_claims": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "pmcid": {"type": "string"},
                    "claim": {"type": "string"},
                },
                "required": ["pmcid", "claim"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["clinical_description", "source_claims"],
    "additionalProperties": False,
}


def generate_clinical_draft(
    *,
    api_key: str,
    project_id: str,
    syndrome_name: str,
    gene_symbol: str,
    sources: tuple[SourceExcerpt, ...],
) -> ClinicalDraft:
    """Demande un texte strictement limité aux sources ouvertes fournies."""
    if not sources:
        raise OpenAIClinicalError("Aucune source vérifiée n’est disponible.")
    source_payload = [
        {"pmcid": source.pmcid, "title": source.title, "abstract": source.abstract}
        for source in sources
    ]
    body = {
        "model": settings.OPENAI_CLINICAL_MODEL,
        "store": False,
        "max_output_tokens": 8000,
        "input": [
            {
                "role": "system",
                "content": (
                    "Rédige en français une description clinique documentaire, "
                    "prudente et non diagnostique. Utilise exclusivement le corpus "
                    "fourni. N’invente aucune citation. Signale les incertitudes et "
                    "associe chaque affirmation à un PMCID du corpus. La description "
                    "clinique doit contenir entre 1 000 et 3 000 mots. Un syndrome ou "
                    "un gène peut être non renseigné : conserve cette absence et "
                    "n’invente aucune association gène-maladie."
                ),
            },
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "syndrome": syndrome_name or "Non renseigné",
                        "gene": gene_symbol or "Non renseigné",
                        "sources": source_payload,
                    },
                    ensure_ascii=False,
                    separators=(",", ":"),
                ),
            },
        ],
        "text": {
            "format": {
                "type": "json_schema",
                "name": "clinical_documentation_draft",
                "strict": True,
                "schema": CLINICAL_DRAFT_SCHEMA,
            }
        },
    }
    headers = {
        "Accept": "application/json",
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "User-Agent": "AlleleFounder-Web/1.0",
    }
    if project_id:
        headers["OpenAI-Project"] = project_id
    request = Request(
        OPENAI_RESPONSES_URL,
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urlopen(  # noqa: S310 - URL HTTPS fixe, corps construit côté serveur.
            request,
            timeout=settings.OPENAI_CLINICAL_TIMEOUT_SECONDS,
        ) as response:
            payload = _read_json(response)
    except HTTPError as error:
        raise OpenAIClinicalError(_safe_http_error_message(error)) from error
    except (URLError, TimeoutError, OSError, ValueError) as error:
        raise OpenAIClinicalError(
            "La génération OpenAI est temporairement indisponible."
        ) from error
    return _parse_draft(payload, allowed_pmcids={source.pmcid for source in sources})


def _safe_http_error_message(error: HTTPError) -> str:
    """Traduit un échec OpenAI sans propager son corps distant."""
    error_code = _openai_error_code(error)
    if error.code in {401, 403}:
        return "La connexion OpenAI a été refusée. Vérifiez votre clé et le projet."
    if error.code == 429 and error_code in {
        "credit_balance_exhausted",
        "insufficient_quota",
    }:
        return (
            "Le compte API OpenAI n’a plus de crédits. Ajoutez des crédits dans "
            "la facturation OpenAI avant de réessayer."
        )
    if error.code == 429:
        return (
            "La limite d’utilisation OpenAI est temporairement atteinte. "
            "Réessayez dans quelques instants."
        )
    if error.code == 404:
        return "Le modèle OpenAI configuré n’est pas accessible à ce compte."
    if error.code == 400:
        return "La requête de génération OpenAI a été refusée comme invalide."
    return "OpenAI ne peut pas générer le brouillon actuellement."


def _openai_error_code(error: HTTPError) -> str:
    try:
        raw = error.read(MAX_ERROR_RESPONSE_BYTES + 1)
        if len(raw) > MAX_ERROR_RESPONSE_BYTES:
            return ""
        payload = json.loads(raw.decode("utf-8"))
        remote_error = payload.get("error", {})
        if not isinstance(remote_error, dict):
            return ""
        return str(remote_error.get("code", "")).strip()
    except (AttributeError, UnicodeDecodeError, json.JSONDecodeError, OSError):
        return ""


def _read_json(response) -> dict[str, object]:
    raw = response.read(MAX_RESPONSE_BYTES + 1)
    if len(raw) > MAX_RESPONSE_BYTES:
        raise ValueError("Réponse OpenAI trop volumineuse.")
    payload = json.loads(raw.decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("Réponse OpenAI inattendue.")
    return payload


def _parse_draft(
    payload: dict[str, object], *, allowed_pmcids: set[str]
) -> ClinicalDraft:
    output_text = _output_text(payload)
    try:
        structured = json.loads(output_text)
    except (TypeError, json.JSONDecodeError) as error:
        raise OpenAIClinicalError("Le brouillon OpenAI est invalide.") from error
    if not isinstance(structured, dict):
        raise OpenAIClinicalError("Le brouillon OpenAI est invalide.")
    description = str(structured.get("clinical_description", "")).strip()
    description_word_count = clinical_description_word_count(description)
    raw_claims = structured.get("source_claims", [])
    if (
        not description
        or len(description) > CLINICAL_DESCRIPTION_MAX_CHARACTERS
        or not (
            CLINICAL_DESCRIPTION_MIN_WORDS
            <= description_word_count
            <= CLINICAL_DESCRIPTION_MAX_WORDS
        )
        or not isinstance(raw_claims, list)
        or not raw_claims
        or len(raw_claims) > 20
    ):
        raise OpenAIClinicalError("Le brouillon OpenAI est invalide.")
    claims: list[DraftClaim] = []
    for raw_claim in raw_claims:
        if not isinstance(raw_claim, dict):
            raise OpenAIClinicalError("Une affirmation OpenAI est invalide.")
        pmcid = str(raw_claim.get("pmcid", "")).strip().upper()
        claim = str(raw_claim.get("claim", "")).strip()
        if pmcid not in allowed_pmcids or not claim or len(claim) > 1000:
            raise OpenAIClinicalError(
                "Le brouillon cite une source absente du corpus vérifié."
            )
        claims.append(DraftClaim(pmcid=pmcid, claim=claim))
    return ClinicalDraft(description=description, claims=tuple(claims))


def _output_text(payload: dict[str, object]) -> str:
    output = payload.get("output", [])
    if not isinstance(output, list):
        raise OpenAIClinicalError("La réponse OpenAI est incomplète.")
    for item in output:
        if not isinstance(item, dict) or item.get("type") != "message":
            continue
        content = item.get("content", [])
        if not isinstance(content, list):
            continue
        for part in content:
            if isinstance(part, dict) and part.get("type") == "output_text":
                return str(part.get("text", ""))
            if isinstance(part, dict) and part.get("type") == "refusal":
                raise OpenAIClinicalError("OpenAI a refusé de produire ce brouillon.")
    raise OpenAIClinicalError("La réponse OpenAI ne contient aucun brouillon.")
