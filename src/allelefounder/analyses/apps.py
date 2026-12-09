"""Configuration de l'application des analyses."""

from django.apps import AppConfig


class AnalysesConfig(AppConfig):
    """Déclare les runs simulés et leur file transactionnelle."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "allelefounder.analyses"
    verbose_name = "Analyses"
