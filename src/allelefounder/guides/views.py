"""Vues du Centre d’aide public et de l’espace de travail."""

from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.utils.http import url_has_allowed_host_and_scheme

from allelefounder.accounts.access import app_access_required


def public_help(request: HttpRequest) -> HttpResponse:
    """Présente les parcours d’accès disponibles sans authentification."""
    return render(request, "guides/public_index.html")


def request_access_help(request: HttpRequest) -> HttpResponse:
    """Explique la demande publique avant la création d'un compte."""
    return render(request, "guides/request_access.html")


def activate_account_help(request: HttpRequest) -> HttpResponse:
    """Explique l'invitation et le choix de la méthode d'authentification."""
    return render(request, "guides/activate_account.html")


def login_help(request: HttpRequest) -> HttpResponse:
    """Explique les connexions par clé d'accès ou mot de passe et TOTP."""
    return render(request, "guides/login.html")


def recover_access_help(request: HttpRequest) -> HttpResponse:
    """Présente les récupérations disponibles et leurs limites actuelles."""
    return render(request, "guides/recover_access.html")


@app_access_required()
def app_help(request: HttpRequest) -> HttpResponse:
    """Présente les aides métier dans le contexte de l’organisation active."""
    return render(request, "guides/app_index.html", _app_context(request))


@app_access_required()
def study_context_help(request: HttpRequest) -> HttpResponse:
    """Explique le contexte clinique, documentaire et préparatoire d'une étude."""
    return render(request, "guides/study_context.html", _app_context(request))


@app_access_required()
def clinical_synthesis_help(request: HttpRequest) -> HttpResponse:
    """Explique la lecture et la révision contrôlée de la synthèse bibliographique."""
    return render(request, "guides/clinical_synthesis.html", _app_context(request))


@app_access_required()
def target_variant_help(request: HttpRequest) -> HttpResponse:
    """Explique la définition structurée de la variante cible."""
    return render(request, "guides/target_variant.html", _app_context(request))


@app_access_required()
def families_help(request: HttpRequest) -> HttpResponse:
    """Explique les familles, individus et relations parentales."""
    return render(request, "guides/families.html", _app_context(request))


@app_access_required()
def groups_help(request: HttpRequest) -> HttpResponse:
    """Explique les rôles, versions et imports de témoins locaux."""
    return render(request, "guides/groups.html", _app_context(request))


@app_access_required()
def sources_help(request: HttpRequest) -> HttpResponse:
    """Explique la sélection locale et le rattachement des sources gérées."""
    return render(request, "guides/sources.html", _app_context(request))


@app_access_required()
def genotypes_help(request: HttpRequest) -> HttpResponse:
    """Explique les preuves explicites et versionnées du génotype cible."""
    return render(request, "guides/genotypes.html", _app_context(request))


@app_access_required()
def review_help(request: HttpRequest) -> HttpResponse:
    """Explique les diagnostics et aperçus compilés avant le gel."""
    return render(request, "guides/review.html", _app_context(request))


@app_access_required()
def freeze_help(request: HttpRequest) -> HttpResponse:
    """Explique le candidat, le manifest et l'approbation immuable."""
    return render(request, "guides/freeze.html", _app_context(request))


@app_access_required()
def analyses_help(request: HttpRequest) -> HttpResponse:
    """Explique la file, les états simulés, les tentatives et la reprise."""
    return render(request, "guides/analyses.html", _app_context(request))


@app_access_required()
def analysis_catalog_help(request: HttpRequest) -> HttpResponse:
    """Explique la publication des profils et releases sans exécution scientifique."""
    return render(request, "guides/analysis_catalog.html", _app_context(request))


def _app_context(request: HttpRequest) -> dict[str, object]:
    return {
        "organization": request.organization,  # type: ignore[attr-defined]
        "membership": request.membership,  # type: ignore[attr-defined]
        "developer_preview": getattr(request, "developer_preview", False),
        "developer_preview_writable": getattr(
            request, "developer_preview_writable", False
        ),
        "return_url": _safe_study_return_url(request),
    }


def _safe_study_return_url(request: HttpRequest) -> str:
    """Accepte uniquement un retour relatif vers le parcours d'une étude."""
    candidate = request.GET.get("next", "")
    if not candidate.startswith(("/app/studies/", "/app/analyses/")):
        return ""
    if not url_has_allowed_host_and_scheme(
        url=candidate,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return ""
    return candidate
