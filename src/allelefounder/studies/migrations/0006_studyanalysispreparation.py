import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("studies", "0005_analytical_groups"),
    ]

    operations = [
        migrations.CreateModel(
            name="StudyAnalysisPreparation",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "inheritance_mode",
                    models.CharField(
                        choices=[
                            ("UNKNOWN", "Indéterminé"),
                            ("AUTOSOMAL_DOMINANT", "Autosomique dominant"),
                            ("AUTOSOMAL_RECESSIVE", "Autosomique récessif"),
                            ("X_LINKED", "Lié à l’X"),
                            ("MITOCHONDRIAL", "Mitochondrial"),
                        ],
                        default="UNKNOWN",
                        max_length=32,
                        verbose_name="mode de transmission",
                    ),
                ),
                (
                    "variant_effect",
                    models.CharField(
                        choices=[
                            ("UNKNOWN", "Indéterminé"),
                            ("DOMINANT", "Dominant"),
                            ("RECESSIVE", "Récessif"),
                            ("ADDITIVE", "Additif"),
                            ("CODOMINANT", "Codominant"),
                        ],
                        default="UNKNOWN",
                        max_length=16,
                        verbose_name="effet du variant",
                    ),
                ),
                (
                    "penetrance",
                    models.CharField(
                        choices=[
                            ("UNKNOWN", "Inconnue"),
                            ("COMPLETE", "Complète"),
                            ("INCOMPLETE", "Incomplète"),
                        ],
                        default="UNKNOWN",
                        max_length=16,
                        verbose_name="pénétrance",
                    ),
                ),
                (
                    "selected_analyses",
                    models.JSONField(
                        blank=True,
                        default=list,
                        verbose_name="analyses sélectionnées",
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "study",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="analysis_preparation",
                        to="studies.study",
                    ),
                ),
                (
                    "updated_by",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="updated_analysis_preparations",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
        ),
    ]
