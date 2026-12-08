import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("evidence", "0004_managed_source_uploads"),
        ("studies", "0002_targetvariant_internal_validation"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="StudySnapshot",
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
                ("version", models.PositiveIntegerField()),
                ("study_revision", models.PositiveIntegerField()),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("CANDIDATE", "À approuver"),
                            ("APPROVED", "Approuvé"),
                        ],
                        default="CANDIDATE",
                        max_length=16,
                    ),
                ),
                (
                    "validation_status",
                    models.CharField(
                        choices=[("SIMULATED_VALID", "Validation locale simulée")],
                        default="SIMULATED_VALID",
                        max_length=24,
                    ),
                ),
                ("review_digest", models.CharField(max_length=64)),
                ("manifest_sha256", models.CharField(max_length=64)),
                ("storage_prefix", models.CharField(max_length=500)),
                ("compiler_version", models.CharField(max_length=80)),
                ("contract_version", models.CharField(max_length=32)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("approved_at", models.DateTimeField(blank=True, null=True)),
                (
                    "approved_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="approved_study_snapshots",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "created_by",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="created_study_snapshots",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "organization",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="study_snapshots",
                        to="accounts.organization",
                    ),
                ),
                (
                    "study",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="snapshots",
                        to="studies.study",
                    ),
                ),
            ],
            options={
                "ordering": ("-created_at",),
                "indexes": [
                    models.Index(
                        fields=["organization", "status", "created_at"],
                        name="snapshots_s_organiz_455aea_idx",
                    )
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("study", "version"),
                        name="unique_snapshot_version_per_study",
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(("status", "APPROVED")),
                        fields=("study", "study_revision"),
                        name="unique_approved_snapshot_per_revision",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="SnapshotArtifact",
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
                ("name", models.CharField(max_length=120)),
                ("storage_key", models.CharField(max_length=500)),
                ("sha256", models.CharField(max_length=64)),
                ("size_bytes", models.PositiveBigIntegerField()),
                ("content_type", models.CharField(max_length=120)),
                (
                    "snapshot",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="artifacts",
                        to="snapshots.studysnapshot",
                    ),
                ),
            ],
            options={
                "ordering": ("name",),
                "constraints": [
                    models.UniqueConstraint(
                        fields=("snapshot", "name"),
                        name="unique_artifact_name_per_snapshot",
                    )
                ],
            },
        ),
        migrations.CreateModel(
            name="SnapshotSource",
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
                ("internal_name", models.CharField(max_length=240)),
                ("sha256", models.CharField(max_length=64)),
                ("size_bytes", models.PositiveBigIntegerField()),
                (
                    "individual",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        to="studies.individual",
                    ),
                ),
                (
                    "snapshot",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="source_references",
                        to="snapshots.studysnapshot",
                    ),
                ),
                (
                    "source_file",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        to="evidence.sourcefile",
                    ),
                ),
            ],
            options={
                "ordering": ("internal_name",),
                "constraints": [
                    models.UniqueConstraint(
                        fields=("snapshot", "individual"),
                        name="unique_snapshot_source_per_individual",
                    ),
                    models.UniqueConstraint(
                        fields=("snapshot", "internal_name"),
                        name="unique_internal_source_name_per_snapshot",
                    ),
                ],
            },
        ),
    ]
