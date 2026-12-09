import django.db.models.deletion
import uuid
from django.conf import settings
from django.db import migrations, models

import allelefounder.studies.models


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("studies", "0004_sampleexternalidentifier"),
    ]

    operations = [
        migrations.CreateModel(
            name="AnalyticalGroup",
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
                    "public_id",
                    models.UUIDField(default=uuid.uuid4, editable=False, unique=True),
                ),
                (
                    "group_code",
                    models.CharField(
                        max_length=80,
                        validators=[allelefounder.studies.models.stable_identifier],
                        verbose_name="code GROUP_LABEL",
                    ),
                ),
                ("version", models.PositiveIntegerField(default=1)),
                ("label", models.CharField(max_length=180, verbose_name="libellé")),
                (
                    "role",
                    models.CharField(
                        choices=[
                            ("STUDIED", "Groupe étudié ou familles porteuses"),
                            ("INDEPENDENT_CONTROL", "Témoins indépendants"),
                            ("DESCRIPTIVE", "Groupe descriptif"),
                            ("EXCLUDED", "Exclus de l’analyse principale"),
                        ],
                        max_length=32,
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("DRAFT", "Brouillon"),
                            ("APPROVED", "Approuvé"),
                            ("SUPERSEDED", "Remplacé"),
                        ],
                        default="DRAFT",
                        max_length=16,
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("approved_at", models.DateTimeField(blank=True, null=True)),
                ("superseded_at", models.DateTimeField(blank=True, null=True)),
                (
                    "approved_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="approved_analytical_groups",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "created_by",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="created_analytical_groups",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "organization",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="analytical_groups",
                        to="accounts.organization",
                    ),
                ),
                (
                    "study",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="analytical_groups",
                        to="studies.study",
                    ),
                ),
                (
                    "supersedes",
                    models.OneToOneField(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="superseded_by",
                        to="studies.analyticalgroup",
                    ),
                ),
            ],
            options={
                "ordering": ("group_code", "-version"),
                "indexes": [
                    models.Index(
                        fields=["organization", "study", "status", "role"],
                        name="studies_ana_organiz_a221b2_idx",
                    )
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("study", "group_code", "version"),
                        name="unique_analytical_group_version",
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(("status", "DRAFT")),
                        fields=("study", "group_code"),
                        name="unique_draft_analytical_group",
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(("status", "APPROVED")),
                        fields=("study", "group_code"),
                        name="unique_approved_analytical_group",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="GroupMembership",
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
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "added_by",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="created_group_memberships",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "group",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="memberships",
                        to="studies.analyticalgroup",
                    ),
                ),
                (
                    "organization",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="group_memberships",
                        to="accounts.organization",
                    ),
                ),
                (
                    "sample",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="group_memberships",
                        to="studies.biologicalsample",
                    ),
                ),
                (
                    "study",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="group_memberships",
                        to="studies.study",
                    ),
                ),
            ],
            options={
                "ordering": (
                    "sample__individual__family__family_code",
                    "sample__individual__individual_code",
                ),
                "indexes": [
                    models.Index(
                        fields=["organization", "study", "group"],
                        name="studies_gro_organiz_4b05c5_idx",
                    )
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("group", "sample"),
                        name="unique_sample_per_group_version",
                    )
                ],
            },
        ),
    ]
