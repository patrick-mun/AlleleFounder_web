"""Formulaires de saisie des brouillons d'étude."""

from django import forms

from .models import Family, Individual, Study, TargetVariant


class RevisionFormMixin(forms.Form):
    """Transporte la révision vue par le navigateur."""

    revision = forms.IntegerField(min_value=1, widget=forms.HiddenInput)


class StudyContextForm(RevisionFormMixin, forms.ModelForm):
    """Contexte fonctionnel et assemblage d'une étude."""

    class Meta:
        model = Study
        fields = (
            "code",
            "name",
            "assembly",
            "description",
            "internal_reference",
            "functional_owner",
        )
        widgets = {"description": forms.Textarea(attrs={"rows": 4})}

    def __init__(self, *args: object, creating: bool = False, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)
        self.fields["revision"].required = not creating
        if creating:
            self.fields["revision"].widget = forms.HiddenInput()

    def clean_code(self) -> str:
        return self.cleaned_data["code"].upper()


class TargetVariantForm(RevisionFormMixin, forms.ModelForm):
    """Définition moléculaire structurée de la cible."""

    class Meta:
        model = TargetVariant
        fields = (
            "gene",
            "chromosome",
            "position_bp",
            "ref",
            "alt",
            "transcript",
            "hgvs_c",
            "hgvs_p",
            "project_variant_id",
            "rsid",
            "validation_status",
            "validation_method",
            "validation_method_details",
            "validated_at",
            "validation_reference",
            "reference_source",
            "reference_confirmed_at",
            "annotation_source",
            "annotation_confirmed_at",
        )
        widgets = {
            "validated_at": forms.DateTimeInput(
                attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"
            ),
            "reference_confirmed_at": forms.DateTimeInput(
                attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"
            ),
            "annotation_confirmed_at": forms.DateTimeInput(
                attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"
            ),
        }

    def __init__(self, *args: object, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)
        self.fields["validation_status"].help_text = (
            "La cible peut être préparée pendant la vérification. Elle doit être "
            "confirmée par une méthode interne avant la compilation des entrées."
        )
        self.fields["validation_method"].help_text = (
            "Par exemple : séquençage Sanger, génotypage TaqMan ou autre analyse "
            "ciblée documentée."
        )
        self.fields[
            "validation_method_details"
        ].help_text = (
            "Obligatoire uniquement si vous choisissez « Autre méthode documentée »."
        )
        self.fields[
            "validation_reference"
        ].help_text = (
            "Identifiant interne facultatif du compte rendu, du lot ou de la procédure."
        )
        self.fields[
            "reference_source"
        ].help_text = (
            "Facultatif : une variante nouvelle ou non répertoriée est acceptée."
        )
        self.fields[
            "annotation_source"
        ].help_text = (
            "Facultatif : l’absence d’annotation externe ne bloque pas l’analyse."
        )
        self.fields["validated_at"].input_formats = ["%Y-%m-%dT%H:%M"]
        self.fields["reference_confirmed_at"].input_formats = ["%Y-%m-%dT%H:%M"]
        self.fields["annotation_confirmed_at"].input_formats = ["%Y-%m-%dT%H:%M"]

    def clean_ref(self) -> str:
        return self.cleaned_data["ref"].upper()

    def clean_alt(self) -> str:
        return self.cleaned_data["alt"].upper()


class FamilyForm(RevisionFormMixin, forms.ModelForm):
    """Ajoute une famille au brouillon."""

    class Meta:
        model = Family
        fields = ("family_code", "label")


class FamilyDeleteForm(RevisionFormMixin):
    """Confirme la révision avant la suppression d'une famille vide."""


class IndividualForm(RevisionFormMixin, forms.ModelForm):
    """Déclare un individu et ses parents dans une famille."""

    source_file = forms.FileField(
        label="Fichier ACPA de l’individu",
        widget=forms.ClearableFileInput(attrs={"accept": ".csv,.tsv,.txt"}),
        help_text=(
            "Sélectionnez un fichier .txt, .tsv ou .csv sur votre ordinateur. "
            "Il sera copié vers le stockage sécurisé configuré pour AlleleFounder."
        ),
    )

    class Meta:
        model = Individual
        fields = (
            "individual_code",
            "sample_id",
            "father",
            "mother",
            "sex",
            "clinical_status",
            "group_label",
            "array_batch",
            "notes_code",
            "include_genomewide",
            "include_target_chromosome",
        )

    def __init__(
        self,
        *args: object,
        family: Family,
        has_active_source: bool = False,
        **kwargs: object,
    ) -> None:
        super().__init__(*args, **kwargs)
        candidates = family.individuals.order_by("individual_code")
        if self.instance.pk:
            candidates = candidates.exclude(pk=self.instance.pk)
        self.fields["father"].queryset = candidates
        self.fields["mother"].queryset = candidates
        self.fields["source_file"].required = not has_active_source
        if has_active_source:
            self.fields["source_file"].help_text = (
                "Laissez ce champ vide pour conserver le fichier actuel, ou "
                "sélectionnez un autre fichier pour le remplacer."
            )
