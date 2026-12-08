from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("evidence", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.RenameField(
            model_name="sourcefile",
            old_name="uploaded_by",
            new_name="registered_by",
        ),
        migrations.AlterField(
            model_name="sourcefile",
            name="registered_by",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="registered_source_files",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            model_name="sourcefile",
            name="storage_backend",
            field=models.CharField(
                choices=[("INSTITUTIONAL_ACPA", "Stockage ACPA institutionnel")],
                default="INSTITUTIONAL_ACPA",
                max_length=32,
                verbose_name="stockage",
            ),
        ),
        migrations.AlterField(
            model_name="sourcefile",
            name="storage_key",
            field=models.CharField(
                blank=True,
                max_length=500,
                null=True,
                verbose_name="clé de stockage",
            ),
        ),
        migrations.AlterField(
            model_name="sourcefile",
            name="status",
            field=models.CharField(
                choices=[
                    ("QUARANTINED", "En quarantaine"),
                    ("REFERENCED", "Référence vérifiée"),
                    ("VALIDATED", "Validé techniquement"),
                    ("REJECTED", "Rejeté"),
                    ("UNAVAILABLE", "Indisponible"),
                ],
                default="QUARANTINED",
                max_length=20,
            ),
        ),
        migrations.AlterField(
            model_name="sourcefile",
            name="scan_status",
            field=models.CharField(
                choices=[
                    ("PENDING", "En attente"),
                    ("REFERENCE_VERIFIED", "Référence et empreinte vérifiées"),
                    ("SIMULATED_CLEAN", "Scan simulé sans alerte"),
                    ("FAILED", "Échec du contrôle"),
                ],
                default="PENDING",
                max_length=24,
            ),
        ),
        migrations.AlterField(
            model_name="individualsource",
            name="assignment_method",
            field=models.CharField(
                choices=[
                    ("MANUAL", "Sélection manuelle"),
                    (
                        "CATALOG_SELECTION",
                        "Sélection dans le stockage institutionnel",
                    ),
                    (
                        "SUGGESTION_CONFIRMED",
                        "Suggestion confirmée manuellement",
                    ),
                ],
                max_length=32,
            ),
        ),
        migrations.AddConstraint(
            model_name="sourcefile",
            constraint=models.UniqueConstraint(
                fields=(
                    "organization",
                    "study",
                    "storage_backend",
                    "storage_key",
                    "sha256",
                ),
                name="unique_source_version_per_study",
            ),
        ),
    ]
