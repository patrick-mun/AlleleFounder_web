"""Configuration de l'application des preuves."""

from django.apps import AppConfig


class EvidenceConfig(AppConfig):
    """Déclare le domaine des sources et preuves individuelles."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "allelefounder.evidence"
    verbose_name = "Sources et preuves"
