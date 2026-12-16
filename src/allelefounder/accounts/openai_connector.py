"""Adaptateur HTTP minimal pour vérifier une connexion OpenAI personnelle."""

from __future__ import annotations

from dataclasses import dataclass
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from django.conf import settings

OPENAI_MODELS_URL = "https://api.openai.com/v1/models"


@dataclass(frozen=True)
class OpenAIConnectionResult:
    """Résultat sûr d'une vérification ne contenant ni clé ni réponse distante."""

    outcome: str
    message: str

    @property
    def succeeded(self) -> bool:
        return self.outcome == "VERIFIED"


def check_openai_connection(
    *, api_key: str, project_id: str = ""
) -> OpenAIConnectionResult:
    """Vérifie une clé sur un point d'accès fixe sans envoyer de donnée métier."""
    headers = {
        "Accept": "application/json",
        "Authorization": f"Bearer {api_key}",
        "User-Agent": "AlleleFounder-Web/1.0",
    }
    if project_id:
        headers["OpenAI-Project"] = project_id
    request = Request(OPENAI_MODELS_URL, headers=headers, method="GET")
    try:
        with urlopen(  # noqa: S310 - URL constante HTTPS, aucune entrée utilisateur.
            request,
            timeout=settings.OPENAI_CONNECTION_TIMEOUT_SECONDS,
        ):
            pass
    except HTTPError as error:
        if error.code in {401, 403}:
            return OpenAIConnectionResult(
                outcome="INVALID",
                message="La clé ou le projet a été refusé par OpenAI.",
            )
        return OpenAIConnectionResult(
            outcome="UNAVAILABLE",
            message="OpenAI répond, mais la connexion ne peut pas être validée.",
        )
    except (TimeoutError, URLError, OSError, ValueError):
        return OpenAIConnectionResult(
            outcome="UNAVAILABLE",
            message="La vérification OpenAI est temporairement indisponible.",
        )
    return OpenAIConnectionResult(
        outcome="VERIFIED",
        message="La connexion OpenAI personnelle est vérifiée.",
    )
