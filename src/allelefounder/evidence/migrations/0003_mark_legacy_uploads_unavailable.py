from django.db import migrations, models


def mark_legacy_uploads_unavailable(apps, schema_editor):
    source_file = apps.get_model("evidence", "SourceFile")
    source_file.objects.filter(storage_key__startswith="quarantine/").update(
        storage_backend="LEGACY_UPLOAD",
        status="UNAVAILABLE",
        error_code="LEGACY_UPLOAD_UNAVAILABLE",
    )


class Migration(migrations.Migration):
    dependencies = [("evidence", "0002_institutional_source_references")]

    operations = [
        migrations.AlterField(
            model_name="sourcefile",
            name="storage_backend",
            field=models.CharField(
                choices=[
                    ("LEGACY_UPLOAD", "Ancien dépôt local"),
                    ("INSTITUTIONAL_ACPA", "Stockage ACPA institutionnel"),
                ],
                default="INSTITUTIONAL_ACPA",
                max_length=32,
                verbose_name="stockage",
            ),
        ),
        migrations.RunPython(
            mark_legacy_uploads_unavailable,
            reverse_code=migrations.RunPython.noop,
        ),
    ]
