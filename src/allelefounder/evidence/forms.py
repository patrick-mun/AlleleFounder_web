"""Formulaires bornés de dépôt, rattachement et preuve cible."""

from django import forms

from allelefounder.studies.models import Individual, Study, stable_identifier

from .models import TargetGenotypeEvidence


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleFileField(forms.FileField):
    widget = MultipleFileInput

    def clean(self, data: object, initial: object = None) -> list[object]:
        clean_one = super().clean
        if isinstance(data, (list, tuple)):
            if len(data) > 10:
                raise forms.ValidationError("Déposez au maximum 10 fichiers à la fois.")
            return [clean_one(item, initial) for item in data]
        return [clean_one(data, initial)]


class SourceUploadForm(forms.Form):
    revision = forms.IntegerField(min_value=1, widget=forms.HiddenInput)
    files = MultipleFileField(
        label="Fichiers synthétiques",
        help_text="Formats UTF-8 .txt, .tsv ou .csv — 10 Mio maximum par fichier.",
    )


class SourceAssignmentForm(forms.Form):
    revision = forms.IntegerField(min_value=1, widget=forms.HiddenInput)
    individual = forms.ModelChoiceField(
        queryset=Individual.objects.none(), label="Individu"
    )

    def __init__(self, *args: object, study: Study, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)
        self.fields["individual"].queryset = study.individuals.select_related(
            "family"
        ).order_by("family__family_code", "individual_code")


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
