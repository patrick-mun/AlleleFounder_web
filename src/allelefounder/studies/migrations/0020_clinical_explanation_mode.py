"""Ajoute le mode d'explication en lecture seule à l'assistant clinique."""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("studies", "0019_alter_clinicalresearchtask_action_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="clinicalrevisionproposal",
            name="explanation_text",
            field=models.TextField(blank=True, max_length=8000),
        ),
        migrations.AddField(
            model_name="clinicalrevisionproposal",
            name="request_kind",
            field=models.CharField(
                choices=[
                    ("EXPLANATION", "Explication en lecture seule"),
                    ("REVISION", "Proposition de révision"),
                ],
                default="REVISION",
                max_length=16,
            ),
        ),
        migrations.AlterField(
            model_name="clinicalresearchtask",
            name="action",
            field=models.CharField(
                choices=[
                    ("SEARCH_SOURCES", "Recherche de sources ouvertes"),
                    ("GENERATE_DRAFT", "Génération d’un brouillon sourcé"),
                    ("EXPLAIN_EXCERPT", "Explication accessible d’un passage"),
                    ("REVISE_EXCERPT", "Révision ponctuelle d’un passage"),
                ],
                max_length=24,
            ),
        ),
    ]
