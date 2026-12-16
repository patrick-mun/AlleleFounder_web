"""Tests du contrat déclaratif de préparation des analyses."""

from django.test import SimpleTestCase

from allelefounder.studies.analysis_preparation import (
    ANALYSIS_PREPARATION_BY_KEY,
    EngineAvailability,
    PreparationSection,
    RequirementLevel,
    optional_files_for_analyses,
    required_files_for_analyses,
    section_requirements_by_level,
)


class AnalysisPreparationRequirementsTests(SimpleTestCase):
    """Vérifie les besoins unitaires et leur fusion déterministe."""

    def test_king_only_requires_sources_and_keeps_families_optional(self) -> None:
        selected = ["KING_KINSHIP"]

        self.assertEqual(
            self._sections(selected, RequirementLevel.REQUIRED),
            (PreparationSection.SOURCES,),
        )
        self.assertEqual(
            self._sections(selected, RequirementLevel.OPTIONAL),
            (PreparationSection.FAMILIES,),
        )
        self.assertEqual(
            self._sections(selected, RequirementLevel.NOT_REQUIRED),
            (
                PreparationSection.TARGET,
                PreparationSection.GROUPS,
                PreparationSection.GENOTYPES,
            ),
        )

    def test_founder_effect_requires_every_study_data_section(self) -> None:
        self.assertEqual(
            self._sections(["FOUNDER_EFFECT"], RequirementLevel.REQUIRED),
            tuple(PreparationSection),
        )
        self.assertEqual(
            self._sections(["FOUNDER_EFFECT"], RequirementLevel.OPTIONAL),
            (),
        )

    def test_founder_pipeline_analyses_require_every_study_section(self) -> None:
        for analysis_key in ("ROH", "PHASING", "LOCAL_LD", "IBS_IBD"):
            with self.subTest(analysis_key=analysis_key):
                self.assertEqual(
                    self._sections([analysis_key], RequirementLevel.REQUIRED),
                    tuple(PreparationSection),
                )
                self.assertEqual(
                    self._sections([analysis_key], RequirementLevel.OPTIONAL),
                    (),
                )

    def test_required_level_wins_when_analyses_are_combined(self) -> None:
        selected = ["KING_KINSHIP", "FOUNDER_EFFECT"]

        self.assertEqual(
            self._sections(selected, RequirementLevel.REQUIRED),
            tuple(PreparationSection),
        )
        self.assertEqual(
            self._sections(selected, RequirementLevel.OPTIONAL),
            (),
        )

    def test_phasing_makes_pedigree_optional(self) -> None:
        self.assertEqual(
            required_files_for_analyses(["PHASING"]),
            ("Jeu PLINK", "Carte génétique", "Panel de référence"),
        )
        self.assertEqual(
            optional_files_for_analyses(["PHASING"]),
            ("Pedigree",),
        )

    def test_internal_pca_does_not_require_a_reference_panel(self) -> None:
        self.assertEqual(required_files_for_analyses(["PCA"]), ("Jeu PLINK",))
        self.assertEqual(optional_files_for_analyses(["PCA"]), ())

    def test_admixture_has_no_invented_requirements_before_implementation(self) -> None:
        self.assertEqual(required_files_for_analyses(["ADMIXTURE_SHANNON"]), ())
        self.assertEqual(optional_files_for_analyses(["ADMIXTURE_SHANNON"]), ())
        self.assertEqual(
            self._sections(["ADMIXTURE_SHANNON"], RequirementLevel.NOT_REQUIRED),
            tuple(PreparationSection),
        )

    def test_engine_availability_matches_observed_engine_contracts(self) -> None:
        self.assertEqual(
            ANALYSIS_PREPARATION_BY_KEY["KING_KINSHIP"].engine_availability,
            EngineAvailability.INDEPENDENT,
        )
        self.assertEqual(
            ANALYSIS_PREPARATION_BY_KEY["ROH"].engine_availability,
            EngineAvailability.FOUNDER_PIPELINE,
        )
        self.assertEqual(
            ANALYSIS_PREPARATION_BY_KEY["ADMIXTURE_SHANNON"].engine_availability,
            EngineAvailability.NOT_IMPLEMENTED,
        )

    @staticmethod
    def _sections(
        selected: list[str],
        level: RequirementLevel,
    ) -> tuple[PreparationSection, ...]:
        return tuple(
            requirement.section
            for requirement in section_requirements_by_level(selected, level)
        )
