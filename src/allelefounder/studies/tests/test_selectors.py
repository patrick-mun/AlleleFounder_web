"""Tests des lectures tenantées et des synthèses d'avancement."""

from django.test import TestCase
from django.utils import timezone

from allelefounder.accounts.models import Organization, User
from allelefounder.studies.analysis_preparation import RequirementLevel
from allelefounder.studies.models import (
    Family,
    Individual,
    Study,
    StudyAnalysisPreparation,
    TargetVariant,
)
from allelefounder.studies.selectors import (
    study_progress_for_organization,
    study_workflow_steps,
)


class StudyProgressSelectorTests(TestCase):
    def setUp(self) -> None:
        self.organization = Organization.objects.create(name="Laboratoire Alpha")
        self.other_organization = Organization.objects.create(name="Laboratoire Bêta")
        self.user = User.objects.create_user(
            "progress@example.test", "long-test-password-2026"
        )

    def _study(self, organization: Organization, code: str) -> Study:
        return Study.objects.create(
            organization=organization,
            code=code,
            name=f"Étude synthétique {code}",
            assembly=Study.Assembly.GRCH38,
            created_by=self.user,
        )

    def test_new_study_starts_with_context_documented(self) -> None:
        study = self._study(self.organization, "SYNTH-01")

        progress = study_progress_for_organization(self.organization)[0]

        self.assertEqual(progress.study, study)
        self.assertEqual(progress.completed_steps, 1)
        self.assertEqual(progress.current_step_label, "Cible")
        self.assertEqual(progress.steps[0].state, "complete")
        self.assertEqual(progress.steps[1].state, "current")
        self.assertEqual(progress.steps[-1].state, "pending")

    def test_progress_never_exposes_another_organization(self) -> None:
        visible = self._study(self.organization, "SYNTH-01")
        self._study(self.other_organization, "SYNTH-02")

        progress = study_progress_for_organization(self.organization)

        self.assertEqual([item.study for item in progress], [visible])

    def test_workflow_distinguishes_all_four_states_and_current_page(self) -> None:
        study = self._study(self.organization, "SYNTH-STATES")

        initial_steps = study_workflow_steps(study, current_route_name="studies:target")

        self.assertEqual(initial_steps[0].state, "entered")
        self.assertEqual(initial_steps[1].state, "empty")
        self.assertTrue(initial_steps[1].is_current)
        self.assertEqual(initial_steps[1].status_label, "Non renseigné")

        target = TargetVariant.objects.create(
            study=study,
            assembly=study.assembly,
            gene="GENE1",
            chromosome=1,
            position_bp=123,
            ref="A",
            alt="G",
            transcript="NM_000001.1",
            hgvs_c="c.123A>G",
            project_variant_id="SYNTH-VAR-1",
        )
        family = Family.objects.create(study=study, family_code="FAM-01")
        Individual.objects.create(
            study=study,
            family=family,
            individual_code="IND-01",
            sample_id="SAMPLE-01",
            group_label="STUDIED",
        )

        partial_steps = study_workflow_steps(study)

        self.assertEqual(partial_steps[1].state, "in_progress")
        self.assertEqual(partial_steps[1].status_label, "En cours")
        self.assertEqual(partial_steps[2].state, "entered")

        target.validation_status = TargetVariant.ValidationStatus.CONFIRMED
        target.validation_method = TargetVariant.ValidationMethod.SANGER
        target.validated_at = timezone.now()
        target.save()

        validated_steps = study_workflow_steps(study)

        self.assertEqual(validated_steps[1].state, "validated")
        self.assertEqual(validated_steps[1].status_label, "Validé")

    def test_workflow_applies_saved_analysis_requirements(self) -> None:
        study = self._study(self.organization, "SYNTH-REQUIREMENTS")
        StudyAnalysisPreparation.objects.create(
            study=study,
            selected_analyses=["KING_KINSHIP"],
            updated_by=self.user,
        )

        steps = study_workflow_steps(study)

        self.assertEqual(steps[1].requirement_level, RequirementLevel.NOT_REQUIRED)
        self.assertTrue(steps[1].is_disabled)
        self.assertEqual(steps[1].displayed_status_label, "Non requis")
        self.assertEqual(steps[2].requirement_level, RequirementLevel.OPTIONAL)
        self.assertFalse(steps[2].is_disabled)
        self.assertEqual(steps[2].displayed_status_label, "Facultatif")
        self.assertEqual(steps[4].requirement_level, RequirementLevel.REQUIRED)
        self.assertFalse(steps[4].is_disabled)

    def test_workflow_stays_unrestricted_without_analysis_selection(self) -> None:
        study = self._study(self.organization, "SYNTH-UNRESTRICTED")

        steps = study_workflow_steps(study)

        self.assertIsNone(steps[1].requirement_level)
        self.assertFalse(steps[1].is_disabled)
        self.assertEqual(steps[1].displayed_status_label, "Non renseigné")
