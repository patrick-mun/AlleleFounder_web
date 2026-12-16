"""Catalogue déclaratif des analyses et des entrées à préparer."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class PreparationSection(StrEnum):
    """Section de données que la préparation peut rendre pertinente."""

    TARGET = "TARGET"
    FAMILIES = "FAMILIES"
    GROUPS = "GROUPS"
    SOURCES = "SOURCES"
    GENOTYPES = "GENOTYPES"


class RequirementLevel(StrEnum):
    """Niveau de nécessité d’une section pour les analyses sélectionnées."""

    REQUIRED = "REQUIRED"
    OPTIONAL = "OPTIONAL"
    NOT_REQUIRED = "NOT_REQUIRED"


class EngineAvailability(StrEnum):
    """Disponibilité observée dans le moteur Effet_fondateur2."""

    INDEPENDENT = "INDEPENDENT"
    FOUNDER_PIPELINE = "FOUNDER_PIPELINE"
    NOT_IMPLEMENTED = "NOT_IMPLEMENTED"


ENGINE_AVAILABILITY_LABELS = {
    EngineAvailability.INDEPENDENT: "Moteur : usage indépendant qualifié",
    EngineAvailability.FOUNDER_PIPELINE: (
        "Moteur : pipeline effet fondateur uniquement"
    ),
    EngineAvailability.NOT_IMPLEMENTED: "Moteur : non implémenté",
}


SECTION_LABELS = {
    PreparationSection.TARGET: "Cible",
    PreparationSection.FAMILIES: "Familles",
    PreparationSection.GROUPS: "Groupes",
    PreparationSection.SOURCES: "Sources",
    PreparationSection.GENOTYPES: "Génotypes",
}


@dataclass(frozen=True)
class PreparationSectionRequirement:
    """Restitue la nécessité calculée d’une section de données."""

    section: PreparationSection
    label: str
    level: RequirementLevel


@dataclass(frozen=True)
class AnalysisPreparationOption:
    """Décrit un choix de préparation sans exécuter de calcul scientifique."""

    key: str
    label: str
    description: str
    required_sections: tuple[PreparationSection, ...]
    required_files: tuple[str, ...]
    engine_availability: EngineAvailability
    optional_sections: tuple[PreparationSection, ...] = ()
    optional_files: tuple[str, ...] = ()
    contract_note: str = ""

    @property
    def qualification_label(self) -> str:
        """Expose un statut moteur compact aux gabarits existants."""
        label = ENGINE_AVAILABILITY_LABELS[self.engine_availability]
        if self.contract_note:
            return f"{label} · {self.contract_note}"
        return label

    @property
    def required_section_values(self) -> str:
        """Sérialise les sections requises pour l’interaction locale."""
        return ",".join(section.value for section in self.required_sections)

    @property
    def optional_section_values(self) -> str:
        """Sérialise les sections facultatives pour l’interaction locale."""
        return ",".join(section.value for section in self.optional_sections)


ANALYSIS_PREPARATION_OPTIONS = (
    AnalysisPreparationOption(
        key="KING_KINSHIP",
        label="Parenté — KING",
        description="Évalue les liens de parenté entre les individus.",
        required_sections=(PreparationSection.SOURCES,),
        optional_sections=(PreparationSection.FAMILIES,),
        required_files=("Jeu PLINK",),
        engine_availability=EngineAvailability.INDEPENDENT,
    ),
    AnalysisPreparationOption(
        key="ROH",
        label="Consanguinité — ROH",
        description="Recherche les segments d’homozygotie à interpréter.",
        required_sections=tuple(PreparationSection),
        required_files=("Jeu PLINK", "Carte génétique"),
        engine_availability=EngineAvailability.FOUNDER_PIPELINE,
        contract_note="mode ROH autonome à développer",
    ),
    AnalysisPreparationOption(
        key="PHASING",
        label="Phasage des haplotypes",
        description="Prépare la reconstruction des haplotypes des individus.",
        required_sections=(
            PreparationSection.TARGET,
            PreparationSection.FAMILIES,
            PreparationSection.GROUPS,
            PreparationSection.SOURCES,
            PreparationSection.GENOTYPES,
        ),
        required_files=("Jeu PLINK", "Carte génétique", "Panel de référence"),
        optional_files=("Pedigree",),
        engine_availability=EngineAvailability.FOUNDER_PIPELINE,
        contract_note="mode phasage autonome à développer",
    ),
    AnalysisPreparationOption(
        key="LOCAL_LD",
        label="Déséquilibre de liaison local",
        description="Prépare l’étude de la structure locale de liaison.",
        required_sections=tuple(PreparationSection),
        required_files=("Jeu PLINK", "Carte génétique"),
        engine_availability=EngineAvailability.FOUNDER_PIPELINE,
        contract_note="mode LD autonome à développer",
    ),
    AnalysisPreparationOption(
        key="IBS_IBD",
        label="Partage IBS / IBD",
        description="Prépare les contrats distincts de partage IBS et d’IBD explicite.",
        required_sections=tuple(PreparationSection),
        required_files=("Jeu PLINK", "Carte génétique", "Panel de référence"),
        engine_availability=EngineAvailability.FOUNDER_PIPELINE,
        contract_note="IBS et IBD restent deux contrats distincts",
    ),
    AnalysisPreparationOption(
        key="PCA",
        label="Structure PCA",
        description="Prépare l’exploration de la structure des données.",
        required_sections=(PreparationSection.SOURCES,),
        required_files=("Jeu PLINK",),
        engine_availability=EngineAvailability.INDEPENDENT,
    ),
    AnalysisPreparationOption(
        key="ADMIXTURE_SHANNON",
        label="ADMIXTURE + Shannon",
        description="Analyse proposée, sans contrat actif dans le moteur actuel.",
        required_sections=(),
        required_files=(),
        engine_availability=EngineAvailability.NOT_IMPLEMENTED,
        contract_note="besoins à qualifier avant raccordement",
    ),
    AnalysisPreparationOption(
        key="FOUNDER_EFFECT",
        label="Effet fondateur",
        description="Prépare la recherche de signatures compatibles.",
        required_sections=(
            PreparationSection.TARGET,
            PreparationSection.FAMILIES,
            PreparationSection.GROUPS,
            PreparationSection.SOURCES,
            PreparationSection.GENOTYPES,
        ),
        required_files=(
            "Jeu PLINK",
            "Carte génétique",
            "Panel de référence",
        ),
        engine_availability=EngineAvailability.FOUNDER_PIPELINE,
    ),
)

ANALYSIS_PREPARATION_BY_KEY = {
    option.key: option for option in ANALYSIS_PREPARATION_OPTIONS
}
ANALYSIS_PREPARATION_CHOICES = tuple(
    (option.key, option.label) for option in ANALYSIS_PREPARATION_OPTIONS
)


def selected_analysis_options(
    selected_keys: list[str] | tuple[str, ...],
) -> tuple[AnalysisPreparationOption, ...]:
    """Retourne les choix connus dans l’ordre stable du catalogue."""
    selected = set(selected_keys)
    return tuple(
        option for option in ANALYSIS_PREPARATION_OPTIONS if option.key in selected
    )


def required_files_for_analyses(
    selected_keys: list[str] | tuple[str, ...],
) -> tuple[str, ...]:
    """Agrège les catégories d’entrée sans résoudre de fichier physique."""
    required: list[str] = []
    for option in selected_analysis_options(selected_keys):
        for file_label in option.required_files:
            if file_label not in required:
                required.append(file_label)
    return tuple(required)


def optional_files_for_analyses(
    selected_keys: list[str] | tuple[str, ...],
) -> tuple[str, ...]:
    """Agrège les fichiers facultatifs sans répéter un fichier obligatoire."""
    required = set(required_files_for_analyses(selected_keys))
    optional: list[str] = []
    for option in selected_analysis_options(selected_keys):
        for file_label in option.optional_files:
            if file_label not in required and file_label not in optional:
                optional.append(file_label)
    return tuple(optional)


def section_requirements_for_analyses(
    selected_keys: list[str] | tuple[str, ...],
) -> tuple[PreparationSectionRequirement, ...]:
    """Fusionne les besoins avec priorité aux sections obligatoires."""
    options = selected_analysis_options(selected_keys)
    required = {section for option in options for section in option.required_sections}
    optional = {
        section for option in options for section in option.optional_sections
    } - required
    return tuple(
        PreparationSectionRequirement(
            section=section,
            label=SECTION_LABELS[section],
            level=(
                RequirementLevel.REQUIRED
                if section in required
                else (
                    RequirementLevel.OPTIONAL
                    if section in optional
                    else RequirementLevel.NOT_REQUIRED
                )
            ),
        )
        for section in PreparationSection
    )


def section_requirements_by_level(
    selected_keys: list[str] | tuple[str, ...],
    level: RequirementLevel,
) -> tuple[PreparationSectionRequirement, ...]:
    """Retourne les sections d’un niveau dans l’ordre du parcours d’étude."""
    return tuple(
        requirement
        for requirement in section_requirements_for_analyses(selected_keys)
        if requirement.level == level
    )
