"""Configuration de l'application des instantanés."""

from django.apps import AppConfig


class SnapshotsConfig(AppConfig):
    """Déclare la compilation et la revue des entrées V2."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "allelefounder.snapshots"
    verbose_name = "Instantanés"
