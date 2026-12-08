import django.core.validators
import django.db.models.deletion
import uuid
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("accounts", "0004_accessrequest"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Family",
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
                    "family_code",
                    models.CharField(
                        max_length=80,
                        validators=[
                            django.core.validators.RegexValidator(
                                message="Utilisez uniquement des lettres, chiffres, points, tirets ou tirets bas, sans espace.",
                                regex="^[A-Za-z0-9][A-Za-z0-9._-]*$",
                            )
                        ],
                        verbose_name="FID",
                    ),
                ),
                (
                    "label",
                    models.CharField(
                        blank=True, max_length=180, verbose_name="libellé"
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={
                "ordering": ("family_code",),
            },
        ),
        migrations.CreateModel(
            name="Study",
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
                    "code",
                    models.CharField(
                        max_length=80,
                        validators=[
                            django.core.validators.RegexValidator(
                                message="Utilisez uniquement des lettres, chiffres, points, tirets ou tirets bas, sans espace.",
                                regex="^[A-Za-z0-9][A-Za-z0-9._-]*$",
                            )
                        ],
                        verbose_name="code projet",
                    ),
                ),
                ("name", models.CharField(max_length=180, verbose_name="nom affiché")),
                (
                    "description",
                    models.TextField(
                        blank=True, max_length=1200, verbose_name="description courte"
                    ),
                ),
                (
                    "internal_reference",
                    models.CharField(
                        blank=True, max_length=120, verbose_name="référence interne"
                    ),
                ),
                (
                    "functional_owner",
                    models.CharField(
                        blank=True,
                        max_length=180,
                        verbose_name="responsable fonctionnel",
                    ),
                ),
                (
                    "assembly",
                    models.CharField(
                        choices=[("GRCh37", "GRCh37"), ("GRCh38", "GRCh38")],
                        max_length=12,
                        verbose_name="assemblage",
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[("DRAFT", "Brouillon")],
                        default="DRAFT",
                        max_length=16,
                        verbose_name="état",
                    ),
                ),
                (
                    "revision",
                    models.PositiveIntegerField(default=1, verbose_name="révision"),
                ),
                (
                    "created_at",
                    models.DateTimeField(auto_now_add=True, verbose_name="créée le"),
                ),
                (
                    "updated_at",
                    models.DateTimeField(auto_now=True, verbose_name="modifiée le"),
                ),
                (
                    "created_by",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="created_studies",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "organization",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="studies",
                        to="accounts.organization",
                    ),
                ),
            ],
            options={
                "ordering": ("-updated_at", "code"),
            },
        ),
        migrations.CreateModel(
            name="Individual",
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
                    "individual_code",
                    models.CharField(
                        max_length=80,
                        validators=[
                            django.core.validators.RegexValidator(
                                message="Utilisez uniquement des lettres, chiffres, points, tirets ou tirets bas, sans espace.",
                                regex="^[A-Za-z0-9][A-Za-z0-9._-]*$",
                            )
                        ],
                        verbose_name="IID",
                    ),
                ),
                (
                    "sample_id",
                    models.CharField(
                        max_length=120,
                        validators=[
                            django.core.validators.RegexValidator(
                                message="Utilisez uniquement des lettres, chiffres, points, tirets ou tirets bas, sans espace.",
                                regex="^[A-Za-z0-9][A-Za-z0-9._-]*$",
                            )
                        ],
                        verbose_name="SAMPLE_ID",
                    ),
                ),
                (
                    "sex",
                    models.CharField(
                        choices=[
                            ("UNKNOWN", "Inconnu"),
                            ("MALE", "Masculin"),
                            ("FEMALE", "Féminin"),
                            ("NOT_APPLICABLE", "Non applicable"),
                        ],
                        default="UNKNOWN",
                        max_length=20,
                    ),
                ),
                (
                    "clinical_status",
                    models.CharField(
                        choices=[
                            ("AFFECTED", "Atteint"),
                            ("UNAFFECTED", "Non atteint"),
                            ("UNKNOWN", "Inconnu"),
                            ("NOT_REPORTED", "Non renseigné"),
                        ],
                        default="NOT_REPORTED",
                        max_length=20,
                    ),
                ),
                (
                    "group_label",
                    models.CharField(
                        max_length=80,
                        validators=[
                            django.core.validators.RegexValidator(
                                message="Utilisez uniquement des lettres, chiffres, points, tirets ou tirets bas, sans espace.",
                                regex="^[A-Za-z0-9][A-Za-z0-9._-]*$",
                            )
                        ],
                        verbose_name="groupe",
                    ),
                ),
                (
                    "array_batch",
                    models.CharField(
                        blank=True,
                        max_length=80,
                        validators=[
                            django.core.validators.RegexValidator(
                                message="Utilisez uniquement des lettres, chiffres, points, tirets ou tirets bas, sans espace.",
                                regex="^[A-Za-z0-9][A-Za-z0-9._-]*$",
                            )
                        ],
                        verbose_name="lot de puce",
                    ),
                ),
                (
                    "notes_code",
                    models.CharField(
                        blank=True,
                        max_length=80,
                        validators=[
                            django.core.validators.RegexValidator(
                                message="Utilisez uniquement des lettres, chiffres, points, tirets ou tirets bas, sans espace.",
                                regex="^[A-Za-z0-9][A-Za-z0-9._-]*$",
                            )
                        ],
                        verbose_name="code de note",
                    ),
                ),
                (
                    "include_genomewide",
                    models.BooleanField(
                        default=True, verbose_name="inclure au génome entier"
                    ),
                ),
                (
                    "include_target_chromosome",
                    models.BooleanField(
                        default=True, verbose_name="inclure au chromosome cible"
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "family",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="individuals",
                        to="studies.family",
                    ),
                ),
                (
                    "father",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="children_as_father",
                        to="studies.individual",
                    ),
                ),
                (
                    "mother",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="children_as_mother",
                        to="studies.individual",
                    ),
                ),
                (
                    "study",
                    models.ForeignKey(
                        editable=False,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="individuals",
                        to="studies.study",
                    ),
                ),
            ],
            options={
                "ordering": ("family__family_code", "individual_code"),
            },
        ),
        migrations.AddField(
            model_name="family",
            name="study",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="families",
                to="studies.study",
            ),
        ),
        migrations.CreateModel(
            name="StudyRevisionEvent",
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
                ("revision", models.PositiveIntegerField()),
                ("action", models.CharField(max_length=80)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "actor",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="study_revision_events",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "study",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="revision_events",
                        to="studies.study",
                    ),
                ),
            ],
            options={
                "ordering": ("-revision",),
            },
        ),
        migrations.CreateModel(
            name="TargetVariant",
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
                    "assembly",
                    models.CharField(
                        choices=[("GRCh37", "GRCh37"), ("GRCh38", "GRCh38")],
                        max_length=12,
                        verbose_name="assemblage",
                    ),
                ),
                (
                    "gene",
                    models.CharField(
                        max_length=80,
                        validators=[
                            django.core.validators.RegexValidator(
                                message="Utilisez uniquement des lettres, chiffres, points, tirets ou tirets bas, sans espace.",
                                regex="^[A-Za-z0-9][A-Za-z0-9._-]*$",
                            )
                        ],
                    ),
                ),
                (
                    "chromosome",
                    models.PositiveSmallIntegerField(
                        validators=[django.core.validators.MinValueValidator(1)]
                    ),
                ),
                (
                    "position_bp",
                    models.PositiveBigIntegerField(
                        validators=[django.core.validators.MinValueValidator(1)]
                    ),
                ),
                (
                    "ref",
                    models.CharField(
                        max_length=200,
                        validators=[
                            django.core.validators.RegexValidator(
                                message="Utilisez uniquement les bases A, C, G et T.",
                                regex="^[ACGT]+$",
                            )
                        ],
                        verbose_name="allèle REF",
                    ),
                ),
                (
                    "alt",
                    models.CharField(
                        max_length=200,
                        validators=[
                            django.core.validators.RegexValidator(
                                message="Utilisez uniquement les bases A, C, G et T.",
                                regex="^[ACGT]+$",
                            )
                        ],
                        verbose_name="allèle ALT",
                    ),
                ),
                ("transcript", models.CharField(max_length=120)),
                ("hgvs_c", models.CharField(max_length=180, verbose_name="HGVS c.")),
                (
                    "hgvs_p",
                    models.CharField(
                        blank=True, max_length=180, verbose_name="HGVS p."
                    ),
                ),
                (
                    "project_variant_id",
                    models.CharField(
                        max_length=120,
                        validators=[
                            django.core.validators.RegexValidator(
                                message="Utilisez uniquement des lettres, chiffres, points, tirets ou tirets bas, sans espace.",
                                regex="^[A-Za-z0-9][A-Za-z0-9._-]*$",
                            )
                        ],
                        verbose_name="identifiant projet",
                    ),
                ),
                (
                    "rsid",
                    models.CharField(
                        blank=True,
                        max_length=40,
                        validators=[
                            django.core.validators.RegexValidator(
                                message="L’identifiant dbSNP doit commencer par « rs » suivi de chiffres.",
                                regex="^rs[0-9]+$",
                            )
                        ],
                        verbose_name="rsID",
                    ),
                ),
                (
                    "reference_source",
                    models.CharField(
                        blank=True,
                        max_length=180,
                        verbose_name="source de confirmation de la référence",
                    ),
                ),
                (
                    "reference_confirmed_at",
                    models.DateTimeField(
                        blank=True, null=True, verbose_name="référence confirmée le"
                    ),
                ),
                (
                    "annotation_source",
                    models.CharField(
                        blank=True,
                        max_length=180,
                        verbose_name="source de confirmation de l’annotation",
                    ),
                ),
                (
                    "annotation_confirmed_at",
                    models.DateTimeField(
                        blank=True, null=True, verbose_name="annotation confirmée le"
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "study",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="target_variant",
                        to="studies.study",
                    ),
                ),
            ],
        ),
        migrations.AddIndex(
            model_name="study",
            index=models.Index(
                fields=["organization", "status", "updated_at"],
                name="studies_stu_organiz_6ace9a_idx",
            ),
        ),
        migrations.AddConstraint(
            model_name="study",
            constraint=models.UniqueConstraint(
                fields=("organization", "code"), name="unique_study_code_per_org"
            ),
        ),
        migrations.AddConstraint(
            model_name="individual",
            constraint=models.UniqueConstraint(
                fields=("family", "individual_code"),
                name="unique_individual_code_per_family",
            ),
        ),
        migrations.AddConstraint(
            model_name="individual",
            constraint=models.UniqueConstraint(
                fields=("study", "sample_id"), name="unique_sample_id_per_study"
            ),
        ),
        migrations.AddConstraint(
            model_name="individual",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("father__isnull", True),
                    models.Q(("father", models.F("id")), _negated=True),
                    _connector="OR",
                ),
                name="individual_not_own_father",
            ),
        ),
        migrations.AddConstraint(
            model_name="individual",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("mother__isnull", True),
                    models.Q(("mother", models.F("id")), _negated=True),
                    _connector="OR",
                ),
                name="individual_not_own_mother",
            ),
        ),
        migrations.AddConstraint(
            model_name="individual",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("father__isnull", True),
                    ("mother__isnull", True),
                    models.Q(("father", models.F("mother")), _negated=True),
                    _connector="OR",
                ),
                name="individual_parents_are_distinct",
            ),
        ),
        migrations.AddConstraint(
            model_name="family",
            constraint=models.UniqueConstraint(
                fields=("study", "family_code"), name="unique_family_code_per_study"
            ),
        ),
        migrations.AddConstraint(
            model_name="studyrevisionevent",
            constraint=models.UniqueConstraint(
                fields=("study", "revision"), name="unique_event_per_study_revision"
            ),
        ),
        migrations.AddConstraint(
            model_name="targetvariant",
            constraint=models.CheckConstraint(
                condition=models.Q(("chromosome__gte", 1), ("chromosome__lte", 22)),
                name="target_chromosome_is_autosomal",
            ),
        ),
        migrations.AddConstraint(
            model_name="targetvariant",
            constraint=models.CheckConstraint(
                condition=models.Q(("ref", models.F("alt")), _negated=True),
                name="target_ref_differs_from_alt",
            ),
        ),
    ]
