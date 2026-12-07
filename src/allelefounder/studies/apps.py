"""Configuration de l'application des études."""

from django.apps import AppConfig


class StudiesConfig(AppConfig):
    """Déclare le domaine de préparation des études."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "allelefounder.studies"
    verbose_name = "Études"
