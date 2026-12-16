"""Formulaires de saisie des brouillons d'étude."""

from django import forms

from .analysis_preparation import ANALYSIS_PREPARATION_CHOICES
from .imports import ControlImportRow, parse_control_import
from .models import (
    AnalyticalGroup,
    BiologicalSample,
    ClinicalRevisionProposal,
    Family,
    Individual,
    SampleExternalIdentifier,
    Study,
    StudyAnalysisPreparation,
    StudyBibliographyReference,
    StudyClinicalContext,
    TargetVariant,
)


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
        self.fields["revision"].widget.attrs["id"] = "study-context-revision"
        self.fields["revision"].required = not creating
        if creating:
            self.fields["revision"].widget = forms.HiddenInput()

    def clean_code(self) -> str:
        return self.cleaned_data["code"].upper()


class StudyClinicalContextForm(RevisionFormMixin, forms.ModelForm):
    """Description clinique et sélection de sources destinées au rapport."""

    selected_references = forms.ModelMultipleChoiceField(
        label="Références retenues",
        queryset=StudyBibliographyReference.objects.none(),
        required=False,
        widget=forms.CheckboxSelectMultiple,
    )

    class Meta:
        model = StudyClinicalContext
        fields = (
            "syndrome_name",
            "gene_symbol",
            "phenotype_terms",
            "clinical_description",
        )
        widgets = {
            "clinical_description": forms.Textarea(
                attrs={
                    "rows": 4,
                    "aria-describedby": "clinical-description-helptext",
                }
            ),
        }
        help_texts = {
            "clinical_description": (
                "Longueur attendue pour le rapport : 1 000 à 3 000 mots."
            ),
        }

    def __init__(
        self,
        *args: object,
        study: Study,
        **kwargs: object,
    ) -> None:
        super().__init__(*args, **kwargs)
        self.fields["revision"].widget.attrs["id"] = "clinical-context-revision"
        references = StudyBibliographyReference.objects.filter(
            study=study,
            is_in_current_corpus=True,
            is_dismissed=False,
        )
        selectable_references = references.filter(
            verification_status=(
                StudyBibliographyReference.VerificationStatus.VERIFIED
            ),
            access_status=StudyBibliographyReference.AccessStatus.OPEN,
            publication_status__in=(
                StudyBibliographyReference.PublicationStatus.CURRENT,
                StudyBibliographyReference.PublicationStatus.CORRECTED,
            ),
        )
        self.fields["selected_references"].queryset = selectable_references
        if not self.is_bound:
            self.initial["selected_references"] = selectable_references.filter(
                is_selected=True
            )

    def clean_gene_symbol(self) -> str:
        return self.cleaned_data["gene_symbol"].upper()


class BibliographyReferenceActionForm(RevisionFormMixin):
    """Confirme la révision avant de retirer ou restaurer une référence."""


class ClinicalRevisionRequestForm(RevisionFormMixin):
    """Demande bornée d'explication ou de réécriture d'un passage clinique."""

    request_kind = forms.ChoiceField(
        label="Je souhaite",
        choices=(
            (ClinicalRevisionProposal.RequestKind.EXPLANATION, "Expliquer"),
            (ClinicalRevisionProposal.RequestKind.REVISION, "Réviser"),
        ),
        initial=ClinicalRevisionProposal.RequestKind.EXPLANATION,
        widget=forms.RadioSelect(attrs={"data-clinical-assistance-mode": "true"}),
    )

    source_excerpt = forms.CharField(
        label="Passage sélectionné",
        max_length=6000,
        strip=False,
        widget=forms.HiddenInput(attrs={"class": "js-clinical-revision-excerpt"}),
    )
    selection_start = forms.IntegerField(
        min_value=0,
        widget=forms.HiddenInput(
            attrs={"class": "js-clinical-revision-selection-start"}
        ),
    )
    selection_end = forms.IntegerField(
        min_value=1,
        widget=forms.HiddenInput(attrs={"class": "js-clinical-revision-selection-end"}),
    )
    instruction = forms.CharField(
        label="Votre demande",
        max_length=1000,
        widget=forms.Textarea(
            attrs={
                "rows": 2,
                "class": "js-clinical-revision-instruction",
                "placeholder": (
                    "Exemple : expliquez ce terme simplement, sans tirer de "
                    "conclusion médicale."
                ),
            }
        ),
    )

    def __init__(
        self,
        *args: object,
        can_revise: bool = True,
        **kwargs: object,
    ) -> None:
        super().__init__(*args, **kwargs)
        if not can_revise:
            self.fields["request_kind"].choices = (
                (ClinicalRevisionProposal.RequestKind.EXPLANATION, "Expliquer"),
            )

    def clean_source_excerpt(self) -> str:
        """Aligne les retours navigateur sur les bornes calculées dans le DOM."""
        excerpt = str(self.cleaned_data["source_excerpt"])
        return excerpt.replace("\r\n", "\n").replace("\r", "\n")

    def clean(self) -> dict[str, object]:
        """Vérifie que les bornes annoncées correspondent au passage transmis."""
        cleaned_data = super().clean()
        excerpt = str(cleaned_data.get("source_excerpt", ""))
        start = cleaned_data.get("selection_start")
        end = cleaned_data.get("selection_end")
        if (
            isinstance(start, int)
            and isinstance(end, int)
            and (end <= start or end - start != len(excerpt))
        ):
            raise forms.ValidationError("La sélection de texte est invalide.")
        return cleaned_data


class ClinicalRevisionActionForm(RevisionFormMixin):
    """Confirme la révision courante avant d'appliquer ou d'écarter un texte."""


class StudyAnalysisPreparationForm(RevisionFormMixin, forms.ModelForm):
    """Choix déclaratifs destinés au document de préparation du run."""

    selected_analyses = forms.MultipleChoiceField(
        label="Analyses à préparer",
        choices=ANALYSIS_PREPARATION_CHOICES,
        required=False,
        widget=forms.CheckboxSelectMultiple,
    )

    class Meta:
        model = StudyAnalysisPreparation
        fields = (
            "inheritance_mode",
            "variant_effect",
            "penetrance",
            "selected_analyses",
        )
        widgets = {
            "inheritance_mode": forms.RadioSelect,
            "variant_effect": forms.RadioSelect,
        }

    def __init__(self, *args: object, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)
        self.fields["revision"].widget.attrs["id"] = "analysis-preparation-revision"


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


class AnalyticalGroupForm(RevisionFormMixin, forms.ModelForm):
    """Édite une version de groupe et ses appartenances explicites."""

    samples = forms.ModelMultipleChoiceField(
        label="Échantillons membres",
        queryset=BiologicalSample.objects.none(),
        required=False,
        widget=forms.CheckboxSelectMultiple,
    )

    class Meta:
        model = AnalyticalGroup
        fields = ("group_code", "label", "role")

    def __init__(self, *args: object, study: Study, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)
        self.fields["samples"].queryset = (
            BiologicalSample.objects.filter(study=study, is_active=True)
            .select_related("individual__family")
            .order_by(
                "individual__family__family_code",
                "individual__individual_code",
            )
        )
        if self.instance.pk:
            self.fields["samples"].initial = self.instance.memberships.values_list(
                "sample_id", flat=True
            )
        if self.instance.supersedes_id:
            self.fields["group_code"].disabled = True

    def clean_group_code(self) -> str:
        return self.cleaned_data["group_code"].strip().upper()


class AnalyticalGroupActionForm(RevisionFormMixin):
    """Confirme la révision pour une transition de groupe."""


class ControlImportForm(RevisionFormMixin, forms.Form):
    """Charge un registre CSV borné de témoins indépendants."""

    registry = forms.FileField(
        label="Registre CSV des témoins",
        widget=forms.ClearableFileInput(attrs={"accept": ".csv,text/csv"}),
        help_text=(
            "Colonnes : FID, IID, SAMPLE_ID, puis SEX, LAB_ISSUER et "
            "LAB_REFERENCE facultatives."
        ),
    )
    parsed_rows: tuple[ControlImportRow, ...] = ()

    def clean_registry(self) -> object:
        upload = self.cleaned_data["registry"]
        self.parsed_rows = parse_control_import(upload)
        return upload


class IndividualForm(RevisionFormMixin, forms.ModelForm):
    """Déclare un individu et ses parents dans une famille."""

    external_identifier_type = forms.ChoiceField(
        label="Type de référence externe",
        required=False,
        choices=(
            ("", "— Aucune référence —"),
            *SampleExternalIdentifier.IdentifierType.choices,
        ),
    )
    external_identifier_issuer = forms.CharField(
        label="Émetteur de la référence",
        max_length=180,
        required=False,
        help_text="Par exemple le laboratoire ou le système de suivi qui a créé la référence.",  # noqa: E501
    )
    external_identifier_value = forms.CharField(
        label="Référence externe",
        max_length=180,
        required=False,
        help_text="Numéro de laboratoire, tube, plaque, puits ou ancien identifiant.",
    )
    source_file = forms.FileField(
        label="Fichier ACPA (facultatif)",
        required=False,
        widget=forms.ClearableFileInput(attrs={"accept": ".csv,.tsv,.txt"}),
        help_text=(
            "Raccourci pour une petite étude : vous pourrez aussi ajouter et "
            "rapprocher les sources plus tard depuis l’étape Sources ACPA."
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
        if has_active_source:
            self.fields["source_file"].help_text = (
                "Laissez ce champ vide pour conserver le fichier actuel, ou "
                "sélectionnez un autre fichier pour le remplacer."
            )

    def clean(self) -> dict[str, object]:
        """Exige les trois composantes lorsqu'une référence externe est saisie."""
        cleaned_data = super().clean()
        external_fields = (
            "external_identifier_type",
            "external_identifier_issuer",
            "external_identifier_value",
        )
        has_external_value = any(cleaned_data.get(field) for field in external_fields)
        if has_external_value:
            for field in external_fields:
                if not cleaned_data.get(field):
                    self.add_error(
                        field,
                        "Renseignez le type, l’émetteur et la valeur de la référence.",
                    )
        return cleaned_data

    def external_identifier_values(self) -> dict[str, str] | None:
        """Retourne la référence externe facultative validée par le formulaire."""
        if not self.cleaned_data.get("external_identifier_value"):
            return None
        return {
            "identifier_type": self.cleaned_data["external_identifier_type"],
            "issuer": self.cleaned_data["external_identifier_issuer"].strip(),
            "value": self.cleaned_data["external_identifier_value"].strip(),
        }
