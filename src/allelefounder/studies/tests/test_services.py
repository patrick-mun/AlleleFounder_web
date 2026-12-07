"""Tests des services transactionnels et révisions."""

from django.test import TestCase

from allelefounder.accounts.models import Organization, User
from allelefounder.studies.models import Study, StudyRevisionEvent
from allelefounder.studies.services import (
    StudyRevisionConflict,
    create_study,
    update_study_context,
)


class StudyServiceTests(TestCase):
    def setUp(self) -> None:
        self.organization = Organization.objects.create(name="Laboratoire Alpha")
        self.user = User.objects.create_user(
            "analyst@example.test", "long-test-password-2026"
        )

    def test_create_study_records_initial_revision_and_audit(self) -> None:
        study = create_study(
            organization=self.organization,
            actor=self.user,
            values={
                "code": "SYNTH-01",
                "name": "Étude synthétique",
                "assembly": Study.Assembly.GRCH38,
                "description": "Données entièrement synthétiques.",
            },
        )

        event = StudyRevisionEvent.objects.get(study=study)
        self.assertEqual(study.revision, 1)
        self.assertEqual(event.action, "study.created")
        self.assertTrue(
            self.organization.audit_events.filter(
                target_id=str(study.public_id), action="study.created"
            ).exists()
        )

    def test_update_rejects_stale_revision_without_overwrite(self) -> None:
        study = create_study(
            organization=self.organization,
            actor=self.user,
            values={
                "code": "SYNTH-01",
                "name": "Étude synthétique",
                "assembly": Study.Assembly.GRCH38,
            },
        )
        update_study_context(
            organization=self.organization,
            study=study,
            actor=self.user,
            expected_revision=1,
            values={"description": "Première modification"},
        )

        with self.assertRaises(StudyRevisionConflict):
            update_study_context(
                organization=self.organization,
                study=study,
                actor=self.user,
                expected_revision=1,
                values={"description": "Écrasement obsolète"},
            )

        study.refresh_from_db()
        self.assertEqual(study.description, "Première modification")
        self.assertEqual(study.revision, 2)
