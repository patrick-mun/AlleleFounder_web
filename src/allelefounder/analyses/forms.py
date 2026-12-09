"""Formulaires bornés des scénarios simulés du lot 6."""

from django import forms

from .models import AnalysisRun


class AnalysisLaunchForm(forms.Form):
    """Transporte une clé idempotente et un scénario explicitement synthétique."""

    launch_token = forms.UUIDField(widget=forms.HiddenInput)
    simulation_scenario = forms.ChoiceField(
        label="Scénario de démonstration",
        choices=AnalysisRun.SimulationScenario.choices,
        help_text=(
            "Aucun outil scientifique n’est exécuté. Les scénarios d’erreur servent "
            "à vérifier le suivi et la reprise."
        ),
    )


class AnalysisFilterForm(forms.Form):
    """Valide les filtres de la liste sans transformer leur absence en erreur."""

    query = forms.CharField(
        label="Rechercher une étude (facultatif)",
        required=False,
        widget=forms.TextInput(attrs={"placeholder": "Code ou nom de l’étude"}),
    )
    status = forms.ChoiceField(
        label="État (facultatif)",
        required=False,
        choices=(("", "Tous les états"), *AnalysisRun.Status.choices),
    )
