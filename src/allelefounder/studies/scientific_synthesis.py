"""Préparation structurée puis synthèse transversale d'un corpus scientifique."""

from __future__ import annotations

import json
import re
from collections import Counter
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
from .openai_clinical import OpenAIClinicalError

OPENAI_RESPONSES_URL = "https://api.openai.com/v1/responses"
MAX_RESPONSE_BYTES = 1_000_000
MAX_SOURCE_CHARACTERS = 600_000

ROLE_VALUES = (
    "CORE_TARGET",
    "GENERAL_SYNDROME",
    "COMPARATOR",
    "EXCLUDED",
)
ROLE_LABELS = {
    "CORE_TARGET": "Cœur de la question",
    "GENERAL_SYNDROME": "Contexte général du syndrome",
    "COMPARATOR": "Comparateur",
    "EXCLUDED": "Hors périmètre de la synthèse",
}
PMCID_PATTERN = re.compile(r"\bPMC\d+\b", re.IGNORECASE)
CITATION_BLOCK_PATTERN = re.compile(
    r"[\[(]\s*(?P<pmcids>(?:PMCID\s*:\s*)?PMC\d+"
    r"(?:\s*[,;]\s*(?:PMCID\s*:\s*)?PMC\d+)*)\s*[\])]",
    re.IGNORECASE,
)
NUMBERED_CITATION_PATTERN = re.compile(r"\[(?:\d+(?:\s*,\s*\d+)*)\]")


@dataclass(frozen=True)
class ArticleDocument:
    """Contenu public d'une publication avec niveau de lecture explicite."""

    pmcid: str
    title: str
    abstract: str
    input_scope: str
    sections: tuple[dict[str, str], ...]


@dataclass(frozen=True)
class EvidenceCard:
    """Fiche de lecture homogène produite avant la synthèse."""

    pmcid: str
    role: str
    input_scope: str
    study_type: str
    population: str
    phenotypes: tuple[str, ...]
    genetics: tuple[str, ...]
    inheritance: str
    methods: tuple[str, ...]
    key_results: tuple[str, ...]
    mechanisms: tuple[str, ...]
    limitations: tuple[str, ...]
    evidence_locations: tuple[str, ...]

    def as_dict(self) -> dict[str, object]:
        return {
            "pmcid": self.pmcid,
            "role": self.role,
            "input_scope": self.input_scope,
            "study_type": self.study_type,
            "population": self.population,
            "phenotypes": list(self.phenotypes),
            "genetics": list(self.genetics),
            "inheritance": self.inheritance,
            "methods": list(self.methods),
            "key_results": list(self.key_results),
            "mechanisms": list(self.mechanisms),
            "limitations": list(self.limitations),
            "evidence_locations": list(self.evidence_locations),
        }


@dataclass(frozen=True)
class SynthesisClaim:
    pmcid: str
    claim: str


@dataclass(frozen=True)
class ScientificSynthesis:
    description: str
    outline: tuple[str, ...]
    claims: tuple[SynthesisClaim, ...]
    citation_order: tuple[str, ...] = ()


@dataclass(frozen=True)
class ClinicalRevision:
    """Proposition bornée qui ne remplace jamais directement le texte source."""

    revised_text: str
    change_summary: str


@dataclass(frozen=True)
class ClinicalExplanation:
    """Explication pédagogique qui ne constitue jamais une modification du texte."""

    explanation_text: str
    scope_note: str


class ClinicalAssistanceScopeError(OpenAIClinicalError):
    """Demande comprise mais incompatible avec le mode d'assistance choisi."""


EVIDENCE_CARD_SCHEMA = {
    "type": "object",
    "properties": {
        "pmcid": {"type": "string"},
        "role": {"type": "string", "enum": list(ROLE_VALUES)},
        "input_scope": {"type": "string", "enum": ["FULL_TEXT", "ABSTRACT_ONLY"]},
        "study_type": {"type": "string"},
        "population": {"type": "string"},
        "phenotypes": {"type": "array", "items": {"type": "string"}},
        "genetics": {"type": "array", "items": {"type": "string"}},
        "inheritance": {"type": "string"},
        "methods": {"type": "array", "items": {"type": "string"}},
        "key_results": {"type": "array", "items": {"type": "string"}},
        "mechanisms": {"type": "array", "items": {"type": "string"}},
        "limitations": {"type": "array", "items": {"type": "string"}},
        "evidence_locations": {"type": "array", "items": {"type": "string"}},
    },
    "required": [
        "pmcid",
        "role",
        "input_scope",
        "study_type",
        "population",
        "phenotypes",
        "genetics",
        "inheritance",
        "methods",
        "key_results",
        "mechanisms",
        "limitations",
        "evidence_locations",
    ],
    "additionalProperties": False,
}

SYNTHESIS_SCHEMA = {
    "type": "object",
    "properties": {
        "clinical_description": {"type": "string"},
        "outline": {"type": "array", "items": {"type": "string"}},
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
    "required": ["clinical_description", "outline", "source_claims"],
    "additionalProperties": False,
}

CLINICAL_REVISION_SCHEMA = {
    "type": "object",
    "properties": {
        "can_revise": {"type": "boolean"},
        "revised_text": {"type": "string"},
        "change_summary": {"type": "string"},
    },
    "required": ["can_revise", "revised_text", "change_summary"],
    "additionalProperties": False,
}

CLINICAL_EXPLANATION_SCHEMA = {
    "type": "object",
    "properties": {
        "can_explain": {"type": "boolean"},
        "explanation_text": {"type": "string"},
        "scope_note": {"type": "string"},
    },
    "required": ["can_explain", "explanation_text", "scope_note"],
    "additionalProperties": False,
}


def extract_evidence_card(
    *,
    api_key: str,
    project_id: str,
    syndrome_name: str,
    gene_symbol: str,
    document: ArticleDocument,
) -> EvidenceCard:
    """Extrait une fiche factuelle depuis un article, sans rédiger la synthèse."""
    content = _article_content(document)
    payload = _request_structured(
        api_key=api_key,
        project_id=project_id,
        schema_name="scientific_evidence_card",
        schema=EVIDENCE_CARD_SCHEMA,
        max_output_tokens=3500,
        system=(
            "Tu extrais une fiche de preuve scientifique en français. N'utilise que "
            "le document fourni. Ne transforme jamais une absence d'information en "
            "résultat négatif. Classe la publication par rapport au syndrome et au "
            "gène cibles. L'un de ces deux critères peut être non renseigné : ne "
            "déduis ni syndrome ni association gène-maladie dans ce cas. Chaque "
            "résultat important doit être localisable par un nom "
            "de section ou un court repère, sans longue citation verbatim. Si le champ "
            "input_scope vaut ABSTRACT_ONLY, indique cette limite explicitement."
        ),
        user={
            "syndrome_cible": syndrome_name or "Non renseigné",
            "gene_cible": gene_symbol or "Non renseigné",
            "pmcid": document.pmcid,
            "titre": document.title,
            "input_scope": document.input_scope,
            "contenu": content,
        },
    )
    return _parse_evidence_card(payload, document=document)


def generate_scientific_synthesis(
    *,
    api_key: str,
    project_id: str,
    syndrome_name: str,
    gene_symbol: str,
    phenotype_terms: str,
    cards: tuple[EvidenceCard, ...],
) -> ScientificSynthesis:
    """Rédige une synthèse thématique depuis les fiches de preuve comparables."""
    usable_cards = tuple(card for card in cards if card.role != "EXCLUDED")
    if not usable_cards:
        raise OpenAIClinicalError(
            "Le corpus ne contient aucune publication pertinente pour la synthèse."
        )
    if not any(card.input_scope == "FULL_TEXT" for card in usable_cards):
        raise OpenAIClinicalError(
            "La synthèse nécessite au moins un texte intégral analysable ; le corpus "
            "ne contient actuellement que des résumés."
        )
    payload = _request_structured(
        api_key=api_key,
        project_id=project_id,
        schema_name="scientific_clinical_synthesis",
        schema=SYNTHESIS_SCHEMA,
        max_output_tokens=9000,
        system=(
            "Rédige en français une synthèse clinique et scientifique de 1 000 à "
            "3 000 mots, prudente et non diagnostique, à partir des seules fiches de "
            "preuve fournies. Organise le texte par thèmes et questions scientifiques, "
            "jamais comme une succession de résumés d'articles. Commence par le "
            "périmètre et le corpus, puis traite le phénotype général, les données "
            "propres au gène cible, les relations génotype-phénotype, les mécanismes, "
            "les implications diagnostiques ou de prise en charge documentées, et "
            "termine par les limites, contradictions et lacunes. Compare explicitement "
            "les sources quand elles convergent ou divergent. Un syndrome ou un gène "
            "peut être non renseigné : conserve cette absence et n'invente aucune "
            "association gène-maladie. Distingue faits "
            "observés, "
            "interprétations des auteurs et hypothèses. Distingue syndrome général, "
            "sous-type et cas isolé. Après chaque affirmation substantielle, "
            "ajoute ses sources sous la forme [PMC1234567] ou "
            "[PMC1234567,PMC7654321]. Ces marqueurs techniques seront convertis "
            "en références numériques avant l'affichage. Ne complète pas "
            "artificiellement la longueur par des répétitions."
        ),
        user={
            "syndrome_cible": syndrome_name or "Non renseigné",
            "gene_cible": gene_symbol or "Non renseigné",
            "termes_phenotypiques": phenotype_terms,
            "fiches_de_preuve": [card.as_dict() for card in usable_cards],
        },
    )
    return _parse_synthesis(
        payload,
        allowed_pmcids={card.pmcid for card in usable_cards},
    )


def generate_clinical_revision(
    *,
    api_key: str,
    project_id: str,
    source_excerpt: str,
    instruction: str,
) -> ClinicalRevision:
    """Propose une réécriture locale sans ajouter de fait ni de citation."""
    payload = _request_structured(
        api_key=api_key,
        project_id=project_id,
        schema_name="clinical_excerpt_revision",
        schema=CLINICAL_REVISION_SCHEMA,
        max_output_tokens=3000,
        system=(
            "Tu révises uniquement le passage scientifique français fourni. "
            "Applique la consigne sans ajouter, supprimer ni modifier aucun fait, "
            "degré d'incertitude, diagnostic, conclusion, source ou marqueur de "
            "citation numérique. Conserve exactement tous les marqueurs comme [1] "
            "ou [1,2]. Ne produis que le passage révisé, sans commentaire incorporé. "
            "Si la consigne exige une information nouvelle ou ne peut pas être "
            "satisfaite dans ces limites, retourne can_revise=false."
        ),
        user={
            "passage_source": source_excerpt,
            "consigne": instruction,
        },
    )
    return _parse_clinical_revision(payload, source_excerpt=source_excerpt)


def generate_clinical_explanation(
    *,
    api_key: str,
    project_id: str,
    source_excerpt: str,
    instruction: str,
) -> ClinicalExplanation:
    """Explique un passage en langage accessible sans proposer de diagnostic."""
    payload = _request_structured(
        api_key=api_key,
        project_id=project_id,
        schema_name="clinical_excerpt_explanation",
        schema=CLINICAL_EXPLANATION_SCHEMA,
        max_output_tokens=3000,
        system=(
            "Tu aides un lecteur à comprendre un terme ou un passage scientifique "
            "ou médical en français accessible. Donne une explication pédagogique "
            "générale, concise et fidèle au passage fourni. Tu peux définir les "
            "notions nécessaires, mais tu ne dois jamais déduire d'information sur "
            "une personne, poser un diagnostic, formuler un conseil médical, ni "
            "présenter une interprétation clinique individuelle. N'invente aucune "
            "source et ne prétends pas vérifier les affirmations du passage. Lorsque "
            "le contexte manque, distingue clairement la définition générale de ce "
            "qui ne peut pas être conclu ici. L'explication est informative et ne "
            "doit contenir aucune proposition de remplacement du texte. Si la demande "
            "ne peut pas être satisfaite dans ces limites, retourne can_explain=false."
        ),
        user={
            "passage_source": source_excerpt,
            "demande": instruction,
        },
    )
    return _parse_clinical_explanation(payload)


def comparative_tables(cards: tuple[EvidenceCard, ...]) -> list[dict[str, object]]:
    """Construit une matrice stable, rendue en tableau uniquement si elle est utile."""
    usable_cards = [card for card in cards if card.role != "EXCLUDED"]
    if len(usable_cards) < 2:
        return []
    return [
        {
            "title": "Comparaison des publications retenues",
            "columns": [
                "Publication",
                "Rôle et niveau de lecture",
                "Type d’étude et population",
                "Phénotypes",
                "Données génétiques et transmission",
                "Résultats clés",
                "Limites",
            ],
            "rows": [
                [
                    card.pmcid,
                    f"{ROLE_LABELS[card.role]} — {card.input_scope}",
                    " — ".join(filter(None, (card.study_type, card.population))),
                    "; ".join(card.phenotypes) or "Non précisé",
                    " — ".join(
                        filter(
                            None,
                            ("; ".join(card.genetics), card.inheritance),
                        )
                    )
                    or "Non précisé",
                    "; ".join(card.key_results) or "Non précisé",
                    "; ".join(card.limitations) or "Non précisé",
                ]
                for card in usable_cards
            ],
        }
    ]


def evidence_card_from_dict(payload: dict[str, object]) -> EvidenceCard:
    """Recharge une fiche déjà contrôlée et conservée en base."""
    document = ArticleDocument(
        pmcid=str(payload.get("pmcid", "")).strip().upper(),
        title="",
        abstract="",
        input_scope=str(payload.get("input_scope", "")),
        sections=(),
    )
    return _parse_evidence_card(payload, document=document)


def _article_content(document: ArticleDocument) -> list[dict[str, str]]:
    if document.input_scope == "FULL_TEXT" and document.sections:
        total_characters = sum(
            len(str(section.get("text", ""))) for section in document.sections
        )
        if total_characters > MAX_SOURCE_CHARACTERS:
            raise OpenAIClinicalError(
                "Le texte intégral dépasse la taille autorisée pour une lecture "
                "complète."
            )
        content: list[dict[str, str]] = []
        for section in document.sections:
            text = str(section.get("text", ""))
            if text:
                content.append({"section": str(section.get("name", "")), "text": text})
        return content
    return [{"section": "Résumé", "text": document.abstract}]


def _request_structured(
    *,
    api_key: str,
    project_id: str,
    schema_name: str,
    schema: dict[str, object],
    max_output_tokens: int,
    system: str,
    user: dict[str, object],
) -> dict[str, object]:
    body = {
        "model": settings.OPENAI_CLINICAL_MODEL,
        "store": False,
        "max_output_tokens": max_output_tokens,
        "input": [
            {"role": "system", "content": system},
            {
                "role": "user",
                "content": json.dumps(user, ensure_ascii=False, separators=(",", ":")),
            },
        ],
        "text": {
            "format": {
                "type": "json_schema",
                "name": schema_name,
                "strict": True,
                "schema": schema,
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
        with urlopen(  # noqa: S310 - URL HTTPS fixe.
            request,
            timeout=settings.OPENAI_CLINICAL_TIMEOUT_SECONDS,
        ) as response:
            raw = response.read(MAX_RESPONSE_BYTES + 1)
    except HTTPError as error:
        if error.code in {401, 403}:
            message = (
                "La connexion OpenAI a été refusée. Vérifiez votre clé et le projet."
            )
        elif error.code == 429:
            message = "La limite d’utilisation OpenAI est temporairement atteinte."
        elif error.code == 404:
            message = "Le modèle OpenAI configuré n’est pas accessible à ce compte."
        else:
            message = "OpenAI ne peut pas préparer la synthèse actuellement."
        raise OpenAIClinicalError(message) from error
    except (URLError, TimeoutError, OSError) as error:
        raise OpenAIClinicalError(
            "La préparation OpenAI est temporairement indisponible."
        ) from error
    if len(raw) > MAX_RESPONSE_BYTES:
        raise OpenAIClinicalError("La réponse OpenAI est trop volumineuse.")
    try:
        response_payload = json.loads(raw.decode("utf-8"))
        structured = json.loads(_output_text(response_payload))
    except (UnicodeDecodeError, json.JSONDecodeError, TypeError) as error:
        raise OpenAIClinicalError(
            "La réponse OpenAI structurée est invalide."
        ) from error
    if not isinstance(structured, dict):
        raise OpenAIClinicalError("La réponse OpenAI structurée est invalide.")
    return structured


def _output_text(payload: object) -> str:
    if not isinstance(payload, dict) or not isinstance(payload.get("output"), list):
        raise OpenAIClinicalError("La réponse OpenAI est incomplète.")
    for item in payload["output"]:
        if not isinstance(item, dict) or item.get("type") != "message":
            continue
        for part in item.get("content", []):
            if isinstance(part, dict) and part.get("type") == "output_text":
                return str(part.get("text", ""))
            if isinstance(part, dict) and part.get("type") == "refusal":
                raise OpenAIClinicalError("OpenAI a refusé de préparer la synthèse.")
    raise OpenAIClinicalError("La réponse OpenAI ne contient aucun résultat.")


def _parse_evidence_card(
    payload: dict[str, object], *, document: ArticleDocument
) -> EvidenceCard:
    pmcid = str(payload.get("pmcid", "")).strip().upper()
    role = str(payload.get("role", "")).strip()
    input_scope = str(payload.get("input_scope", "")).strip()
    if (
        pmcid != document.pmcid
        or role not in ROLE_VALUES
        or input_scope != document.input_scope
    ):
        raise OpenAIClinicalError("La fiche de preuve OpenAI est invalide.")
    card = EvidenceCard(
        pmcid=pmcid,
        role=role,
        input_scope=input_scope,
        study_type=_bounded_text(payload.get("study_type")),
        population=_bounded_text(payload.get("population")),
        phenotypes=_bounded_strings(payload.get("phenotypes")),
        genetics=_bounded_strings(payload.get("genetics")),
        inheritance=_bounded_text(payload.get("inheritance")),
        methods=_bounded_strings(payload.get("methods")),
        key_results=_bounded_strings(payload.get("key_results")),
        mechanisms=_bounded_strings(payload.get("mechanisms")),
        limitations=_bounded_strings(payload.get("limitations")),
        evidence_locations=_bounded_strings(payload.get("evidence_locations")),
    )
    if not card.key_results or (
        card.input_scope == "FULL_TEXT" and not card.evidence_locations
    ):
        raise OpenAIClinicalError("La fiche de preuve OpenAI est incomplète.")
    return card


def _parse_synthesis(
    payload: dict[str, object], *, allowed_pmcids: set[str]
) -> ScientificSynthesis:
    source_description = str(payload.get("clinical_description", "")).strip()
    description, citation_order = _number_source_citations(
        source_description,
        allowed_pmcids=allowed_pmcids,
    )
    word_count = clinical_description_word_count(description)
    outline = _bounded_strings(payload.get("outline"), maximum_items=12)
    raw_claims = payload.get("source_claims")
    if (
        not description
        or len(description) > CLINICAL_DESCRIPTION_MAX_CHARACTERS
        or not CLINICAL_DESCRIPTION_MIN_WORDS
        <= word_count
        <= CLINICAL_DESCRIPTION_MAX_WORDS
        or not outline
        or not isinstance(raw_claims, list)
        or not raw_claims
    ):
        raise OpenAIClinicalError("La synthèse OpenAI est invalide.")
    claims: list[SynthesisClaim] = []
    for item in raw_claims[:60]:
        if not isinstance(item, dict):
            raise OpenAIClinicalError("Une affirmation OpenAI est invalide.")
        pmcid = str(item.get("pmcid", "")).strip().upper()
        claim = str(item.get("claim", "")).strip()
        if pmcid not in allowed_pmcids or not claim or len(claim) > 1000:
            raise OpenAIClinicalError(
                "La synthèse cite une source absente du corpus préparé."
            )
        claims.append(SynthesisClaim(pmcid=pmcid, claim=claim))
    if not {claim.pmcid for claim in claims} <= set(citation_order):
        raise OpenAIClinicalError(
            "La synthèse ne relie pas toutes ses affirmations à une citation visible."
        )
    return ScientificSynthesis(
        description=description,
        outline=outline,
        claims=tuple(claims),
        citation_order=citation_order,
    )


def _parse_clinical_revision(
    payload: dict[str, object], *, source_excerpt: str
) -> ClinicalRevision:
    if payload.get("can_revise") is not True:
        raise ClinicalAssistanceScopeError(
            "La correction demandée dépasse le périmètre d'une révision locale."
        )
    revised_text = str(payload.get("revised_text", "")).strip()
    change_summary = str(payload.get("change_summary", "")).strip()
    if (
        not revised_text
        or revised_text == source_excerpt.strip()
        or len(revised_text) > 8000
        or not change_summary
        or len(change_summary) > 1000
    ):
        raise OpenAIClinicalError("La proposition de correction OpenAI est invalide.")
    source_citations = Counter(_normalized_citations(source_excerpt))
    revised_citations = Counter(_normalized_citations(revised_text))
    if source_citations != revised_citations:
        raise OpenAIClinicalError(
            "La proposition a modifié les citations du passage et a été refusée."
        )
    return ClinicalRevision(
        revised_text=revised_text,
        change_summary=change_summary,
    )


def _parse_clinical_explanation(payload: dict[str, object]) -> ClinicalExplanation:
    if payload.get("can_explain") is not True:
        raise ClinicalAssistanceScopeError(
            "Cette demande dépasse le périmètre de l'aide à la compréhension."
        )
    explanation_text = str(payload.get("explanation_text", "")).strip()
    scope_note = str(payload.get("scope_note", "")).strip()
    if (
        not explanation_text
        or len(explanation_text) > 8000
        or not scope_note
        or len(scope_note) > 1000
    ):
        raise OpenAIClinicalError("L'explication OpenAI est invalide.")
    return ClinicalExplanation(
        explanation_text=explanation_text,
        scope_note=scope_note,
    )


def _normalized_citations(text: str) -> tuple[str, ...]:
    return tuple(
        re.sub(r"\s+", "", marker) for marker in NUMBERED_CITATION_PATTERN.findall(text)
    )


def _number_source_citations(
    description: str,
    *,
    allowed_pmcids: set[str],
) -> tuple[str, tuple[str, ...]]:
    """Convertit les marqueurs PMCID contrôlés en citations Vancouver."""
    citation_order: list[str] = []

    def replace_citation(match: re.Match[str]) -> str:
        pmcids = tuple(PMCID_PATTERN.findall(match.group("pmcids").upper()))
        numbers: list[int] = []
        for pmcid in pmcids:
            if pmcid not in allowed_pmcids:
                raise OpenAIClinicalError(
                    "La synthèse contient une citation absente du corpus préparé."
                )
            if pmcid not in citation_order:
                citation_order.append(pmcid)
            citation_number = citation_order.index(pmcid) + 1
            if citation_number not in numbers:
                numbers.append(citation_number)
        return f"[{','.join(str(number) for number in numbers)}]"

    numbered_description = CITATION_BLOCK_PATTERN.sub(replace_citation, description)
    if not citation_order or PMCID_PATTERN.search(numbered_description):
        raise OpenAIClinicalError(
            "La synthèse contient une citation absente du corpus préparé."
        )
    return numbered_description, tuple(citation_order)


def _bounded_text(value: object) -> str:
    return str(value or "").strip()[:2000]


def _bounded_strings(value: object, *, maximum_items: int = 20) -> tuple[str, ...]:
    if not isinstance(value, list):
        raise OpenAIClinicalError("La fiche de preuve OpenAI est invalide.")
    return tuple(
        str(item).strip()[:1000] for item in value[:maximum_items] if str(item).strip()
    )
