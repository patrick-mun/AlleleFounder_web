"""Tests des lectures tenantées et des synthèses d'avancement."""

from django.test import TestCase

from allelefounder.accounts.models import Organization, User
from allelefounder.studies.models import Study
from allelefounder.studies.selectors import study_progress_for_organization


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
