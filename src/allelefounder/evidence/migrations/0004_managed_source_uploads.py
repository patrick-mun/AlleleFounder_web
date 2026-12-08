from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("evidence", "0003_mark_legacy_uploads_unavailable")]

    operations = [
        migrations.AlterField(
            model_name="sourcefile",
            name="storage_backend",
            field=models.CharField(
                choices=[
                    ("LEGACY_UPLOAD", "Ancien dépôt local"),
                    ("MANAGED_UPLOAD", "Stockage géré par AlleleFounder"),
                    (
                        "INSTITUTIONAL_ACPA",
                        "Ancienne référence institutionnelle",
                    ),
                ],
                default="MANAGED_UPLOAD",
                max_length=32,
                verbose_name="stockage",
            ),
        ),
    ]
