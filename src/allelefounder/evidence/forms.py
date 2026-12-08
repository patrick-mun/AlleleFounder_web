"""Formulaire borné de preuve du génotype cible."""

from django import forms

from allelefounder.studies.models import stable_identifier

from .models import TargetGenotypeEvidence


class GenotypeEvidenceForm(forms.Form):
    revision = forms.IntegerField(min_value=1, widget=forms.HiddenInput)
    genotype = forms.CharField(label="Génotype cible", max_length=401)
    genotype_source = forms.CharField(
        label="Identifiant de la source", max_length=120, validators=[stable_identifier]
    )
    measurement_method = forms.CharField(
        label="Méthode de mesure", max_length=120, validators=[stable_identifier]
    )
    verification_status = forms.ChoiceField(
        label="Niveau de vérification",
        choices=TargetGenotypeEvidence.VerificationStatus.choices,
    )

    def clean_genotype(self) -> str:
        return self.cleaned_data["genotype"].strip().upper().replace("|", "/")
