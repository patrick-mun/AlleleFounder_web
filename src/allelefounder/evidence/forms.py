"""Formulaire borné de preuve du génotype cible."""

from django import forms

from allelefounder.studies.models import BiologicalSample, Study, stable_identifier

from .models import TargetGenotypeEvidence


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleFileField(forms.FileField):
    def clean(self, data: object, initial: object = None) -> list[object]:
        clean_one = super().clean
        if isinstance(data, (list, tuple)):
            return [clean_one(item, initial) for item in data]
        return [clean_one(data, initial)]


class BatchSourceUploadForm(forms.Form):
    revision = forms.IntegerField(min_value=1, widget=forms.HiddenInput)
    files = MultipleFileField(
        label="Fichiers ACPA",
        widget=MultipleFileInput(attrs={"accept": ".txt,.tsv,.csv"}),
    )


class AssignmentConfirmationForm(forms.Form):
    revision = forms.IntegerField(min_value=1, widget=forms.HiddenInput)
    sample = forms.ModelChoiceField(
        label="Échantillon confirmé",
        queryset=BiologicalSample.objects.none(),
        empty_label=None,
    )

    def __init__(self, *args: object, study: Study, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)
        self.fields["sample"].queryset = (
            BiologicalSample.objects.filter(study=study, is_active=True)
            .select_related("individual__family")
            .order_by("individual__family__family_code", "sample_id")
        )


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
