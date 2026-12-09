"""Formulaires bornés des scénarios simulés du lot 6."""

import json

from django import forms

from allelefounder.studies.models import Study

from .models import (
    AnalysisProfileVersion,
    AnalysisRun,
    EngineRelease,
    PlanApproval,
    ProfileEngineCompatibility,
    ReferenceAssetVersion,
)
from .selectors import compatible_reference_assets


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


class ReferenceCatalogFilterForm(forms.Form):
    """Sélectionne un triplet publié sans accepter d'URL ou de chemin libre."""

    profile = forms.ModelChoiceField(
        label="Profil publié",
        queryset=AnalysisProfileVersion.objects.none(),
    )
    engine_release = forms.ModelChoiceField(
        label="Release qualifiée",
        queryset=EngineRelease.objects.none(),
    )
    assembly = forms.ChoiceField(
        label="Assemblage",
        choices=Study.Assembly.choices,
    )

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.fields["profile"].queryset = AnalysisProfileVersion.objects.filter(
            status=AnalysisProfileVersion.Status.PUBLISHED
        )
        self.fields["engine_release"].queryset = EngineRelease.objects.filter(
            status=EngineRelease.Status.QUALIFIED
        )

    def clean(self) -> dict[str, object]:
        cleaned_data = super().clean()
        profile = cleaned_data.get("profile")
        engine_release = cleaned_data.get("engine_release")
        assembly = cleaned_data.get("assembly")
        if (
            profile
            and engine_release
            and assembly
            and not (
                ProfileEngineCompatibility.objects.filter(
                    profile=profile,
                    engine_release=engine_release,
                    assembly=assembly,
                ).exists()
            )
        ):
            raise forms.ValidationError(
                "Ce profil, cette release et cet assemblage ne sont pas compatibles."
            )
        return cleaned_data


class ResolvedPlanForm(forms.Form):
    """Sélectionne uniquement des contrats publiés et des références compatibles."""

    profile = forms.ModelChoiceField(
        label="Profil publié", queryset=AnalysisProfileVersion.objects.none()
    )
    engine_release = forms.ModelChoiceField(
        label="Release qualifiée", queryset=EngineRelease.objects.none()
    )
    references = forms.ModelMultipleChoiceField(
        label="Références publiées compatibles",
        queryset=ReferenceAssetVersion.objects.none(),
        help_text="Sélectionnez une version au plus pour chaque usage requis.",
    )
    analyst_options_json = forms.CharField(
        label="Options analyste autorisées",
        required=False,
        initial="{}",
        widget=forms.Textarea(attrs={"rows": 5}),
        help_text=(
            "Objet JSON facultatif. Seules les clés déclarées et bornées par le "
            "profil sont acceptées."
        ),
    )

    def __init__(self, *args, snapshot, **kwargs) -> None:
        self.snapshot = snapshot
        super().__init__(*args, **kwargs)
        profiles = AnalysisProfileVersion.objects.filter(
            status=AnalysisProfileVersion.Status.PUBLISHED,
            supported_assemblies__contains=[snapshot.study.assembly],
        )
        releases = EngineRelease.objects.filter(
            status=EngineRelease.Status.QUALIFIED,
            profile_compatibilities__assembly=snapshot.study.assembly,
            profile_compatibilities__profile__status=(
                AnalysisProfileVersion.Status.PUBLISHED
            ),
        ).distinct()
        self.fields["profile"].queryset = profiles
        self.fields["engine_release"].queryset = releases
        profile_id = (
            self.data.get("profile") if self.is_bound else self.initial.get("profile")
        )
        release_id = (
            self.data.get("engine_release")
            if self.is_bound
            else self.initial.get("engine_release")
        )
        if profile_id and release_id:
            profile = profiles.filter(pk=profile_id).first()
            engine_release = releases.filter(pk=release_id).first()
            if profile and engine_release:
                self.fields["references"].queryset = compatible_reference_assets(
                    profile=profile,
                    engine_release=engine_release,
                    assembly=snapshot.study.assembly,
                )

    def clean(self) -> dict[str, object]:
        cleaned_data = super().clean()
        profile = cleaned_data.get("profile")
        engine_release = cleaned_data.get("engine_release")
        if (
            profile
            and engine_release
            and not ProfileEngineCompatibility.objects.filter(
                profile=profile,
                engine_release=engine_release,
                assembly=self.snapshot.study.assembly,
            ).exists()
        ):
            raise forms.ValidationError(
                "Ce profil et cette release ne sont pas compatibles avec l’étude."
            )
        raw_options = cleaned_data.get("analyst_options_json") or "{}"
        try:
            options = json.loads(raw_options)
        except json.JSONDecodeError as error:
            raise forms.ValidationError(
                "Les options doivent être un objet JSON."
            ) from error
        if not isinstance(options, dict):
            raise forms.ValidationError("Les options doivent être un objet JSON.")
        cleaned_data["analyst_options"] = options
        return cleaned_data


class PlanCatalogFilterForm(forms.Form):
    """Charge un triplet compatible avant d'afficher ses références."""

    profile = forms.ModelChoiceField(
        label="Profil publié", queryset=AnalysisProfileVersion.objects.none()
    )
    engine_release = forms.ModelChoiceField(
        label="Release qualifiée", queryset=EngineRelease.objects.none()
    )

    def __init__(self, *args, snapshot, **kwargs) -> None:
        self.snapshot = snapshot
        super().__init__(*args, **kwargs)
        self.fields["profile"].queryset = AnalysisProfileVersion.objects.filter(
            status=AnalysisProfileVersion.Status.PUBLISHED,
            supported_assemblies__contains=[snapshot.study.assembly],
        )
        self.fields["engine_release"].queryset = EngineRelease.objects.filter(
            status=EngineRelease.Status.QUALIFIED,
            profile_compatibilities__assembly=snapshot.study.assembly,
        ).distinct()

    def clean(self) -> dict[str, object]:
        cleaned_data = super().clean()
        profile = cleaned_data.get("profile")
        engine_release = cleaned_data.get("engine_release")
        if (
            profile
            and engine_release
            and not ProfileEngineCompatibility.objects.filter(
                profile=profile,
                engine_release=engine_release,
                assembly=self.snapshot.study.assembly,
            ).exists()
        ):
            raise forms.ValidationError(
                "Ce profil et cette release ne sont pas compatibles avec l’étude."
            )
        return cleaned_data


class PlanDecisionForm(forms.Form):
    """Transporte une décision humaine sur une empreinte affichée."""

    kind = forms.ChoiceField(
        choices=PlanApproval.Kind.choices, widget=forms.HiddenInput
    )
    reviewed_sha256 = forms.CharField(max_length=64, widget=forms.HiddenInput)
    verdict = forms.ChoiceField(label="Décision", choices=PlanApproval.Verdict.choices)
    justification = forms.CharField(
        label="Justification (obligatoire en cas de refus)",
        required=False,
        max_length=1200,
        widget=forms.Textarea(attrs={"rows": 3}),
    )
