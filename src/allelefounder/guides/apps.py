"""Configuration de l’application de documentation utilisateur."""

from django.apps import AppConfig


class GuidesConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "allelefounder.guides"
    verbose_name = "Centre d’aide"
