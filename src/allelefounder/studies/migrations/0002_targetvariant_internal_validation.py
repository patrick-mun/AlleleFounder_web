from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("studies", "0001_initial")]

    operations = [
        migrations.AddField(
            model_name="targetvariant",
            name="validated_at",
            field=models.DateTimeField(
                blank=True, null=True, verbose_name="cible validée le"
            ),
        ),
        migrations.AddField(
            model_name="targetvariant",
            name="validation_method",
            field=models.CharField(
                blank=True,
                choices=[
                    ("SANGER", "Séquençage Sanger"),
                    ("TAQMAN", "Génotypage TaqMan"),
                    ("TARGETED_ASSAY", "Autre analyse ciblée"),
                    ("OTHER", "Autre méthode documentée"),
                ],
                max_length=24,
                verbose_name="méthode de validation",
            ),
        ),
        migrations.AddField(
            model_name="targetvariant",
            name="validation_method_details",
            field=models.CharField(
                blank=True,
                max_length=180,
                verbose_name="précision sur la méthode",
            ),
        ),
        migrations.AddField(
            model_name="targetvariant",
            name="validation_reference",
            field=models.CharField(
                blank=True,
                max_length=180,
                verbose_name="référence interne de validation",
            ),
        ),
        migrations.AddField(
            model_name="targetvariant",
            name="validation_status",
            field=models.CharField(
                choices=[("PENDING", "À confirmer"), ("CONFIRMED", "Confirmée")],
                default="PENDING",
                max_length=16,
                verbose_name="validation interne de la cible",
            ),
        ),
        migrations.AlterField(
            model_name="targetvariant",
            name="annotation_confirmed_at",
            field=models.DateTimeField(
                blank=True,
                null=True,
                verbose_name="source d’annotation consultée le",
            ),
        ),
        migrations.AlterField(
            model_name="targetvariant",
            name="annotation_source",
            field=models.CharField(
                blank=True,
                max_length=180,
                verbose_name="source externe d’annotation (facultative)",
            ),
        ),
        migrations.AlterField(
            model_name="targetvariant",
            name="reference_confirmed_at",
            field=models.DateTimeField(
                blank=True,
                null=True,
                verbose_name="source de référence consultée le",
            ),
        ),
        migrations.AlterField(
            model_name="targetvariant",
            name="reference_source",
            field=models.CharField(
                blank=True,
                max_length=180,
                verbose_name="source externe de référence (facultative)",
            ),
        ),
    ]
