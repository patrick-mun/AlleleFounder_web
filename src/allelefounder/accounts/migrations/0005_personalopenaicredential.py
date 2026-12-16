import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0004_accessrequest"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="PersonalOpenAICredential",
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
                ("encrypted_api_key", models.TextField(editable=False)),
                (
                    "key_hint",
                    models.CharField(
                        editable=False, max_length=4, verbose_name="repère de clé"
                    ),
                ),
                (
                    "project_id",
                    models.CharField(
                        blank=True, max_length=120, verbose_name="identifiant de projet"
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("UNVERIFIED", "À vérifier"),
                            ("VERIFIED", "Connexion vérifiée"),
                            ("INVALID", "Clé refusée"),
                            ("UNAVAILABLE", "Service indisponible"),
                        ],
                        default="UNVERIFIED",
                        max_length=16,
                        verbose_name="état",
                    ),
                ),
                (
                    "last_checked_at",
                    models.DateTimeField(
                        blank=True, null=True, verbose_name="dernière vérification"
                    ),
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
                    "user",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="personal_openai_credential",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "verbose_name": "connexion OpenAI personnelle",
                "verbose_name_plural": "connexions OpenAI personnelles",
            },
        ),
    ]
