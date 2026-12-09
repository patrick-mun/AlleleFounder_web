"""Tests des services transactionnels et révisions."""

from django.core.exceptions import ValidationError
from django.test import TestCase

from allelefounder.accounts.models import Organization, User
from allelefounder.studies.models import (
    BiologicalSample,
    Family,
    Individual,
    Study,
    StudyRevisionEvent,
)
from allelefounder.studies.services import (
    StudyRevisionConflict,
    create_individual,
    create_study,
    delete_empty_family,
    update_individual,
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

    def test_delete_empty_family_advances_revision_and_records_audit(self) -> None:
        study = create_study(
            organization=self.organization,
            actor=self.user,
            values={
                "code": "SYNTH-01",
                "name": "Étude synthétique",
                "assembly": Study.Assembly.GRCH38,
            },
        )
        family = Family.objects.create(study=study, family_code="FAM-ERROR")

        delete_empty_family(
            organization=self.organization,
            study=study,
            family=family,
            actor=self.user,
            expected_revision=study.revision,
        )

        study.refresh_from_db()
        self.assertFalse(Family.objects.filter(pk=family.pk).exists())
        self.assertEqual(study.revision, 2)
        self.assertTrue(
            study.revision_events.filter(action="study.family_deleted").exists()
        )

    def test_delete_family_refuses_to_cascade_to_individuals(self) -> None:
        study = create_study(
            organization=self.organization,
            actor=self.user,
            values={
                "code": "SYNTH-01",
                "name": "Étude synthétique",
                "assembly": Study.Assembly.GRCH38,
            },
        )
        family = Family.objects.create(study=study, family_code="FAM-01")
        Individual.objects.create(
            study=study,
            family=family,
            individual_code="IND-01",
            sample_id="SAMPLE-01",
            group_label="GROUP-A",
        )

        with self.assertRaisesMessage(ValidationError, "contient des individus"):
            delete_empty_family(
                organization=self.organization,
                study=study,
                family=family,
                actor=self.user,
                expected_revision=study.revision,
            )

        self.assertTrue(Family.objects.filter(pk=family.pk).exists())

    def test_create_individual_always_creates_primary_sample(self) -> None:
        study = create_study(
            organization=self.organization,
            actor=self.user,
            values={
                "code": "SYNTH-SAMPLE",
                "name": "Étude synthétique",
                "assembly": Study.Assembly.GRCH38,
            },
        )
        family = Family.objects.create(study=study, family_code="FAM-01")

        individual = create_individual(
            organization=self.organization,
            study=study,
            family=family,
            actor=self.user,
            expected_revision=study.revision,
            values={
                "individual_code": "IND-01",
                "sample_id": "SAMPLE-01",
                "group_label": "GROUP-A",
            },
        )

        sample = BiologicalSample.objects.get(individual=individual)
        self.assertEqual(sample.sample_id, "SAMPLE-01")
        self.assertTrue(sample.is_primary)
        self.assertTrue(sample.is_active)

    def test_update_individual_synchronizes_primary_sample_id(self) -> None:
        study = create_study(
            organization=self.organization,
            actor=self.user,
            values={
                "code": "SYNTH-SYNC",
                "name": "Étude synthétique",
                "assembly": Study.Assembly.GRCH38,
            },
        )
        family = Family.objects.create(study=study, family_code="FAM-01")
        individual = create_individual(
            organization=self.organization,
            study=study,
            family=family,
            actor=self.user,
            expected_revision=study.revision,
            values={
                "individual_code": "IND-01",
                "sample_id": "SAMPLE-01",
                "group_label": "GROUP-A",
            },
        )
        study.refresh_from_db()

        update_individual(
            organization=self.organization,
            study=study,
            family=family,
            individual=individual,
            actor=self.user,
            expected_revision=study.revision,
            values={
                "individual_code": "IND-01",
                "sample_id": "SAMPLE-RENAMED",
                "group_label": "GROUP-A",
            },
        )

        sample = BiologicalSample.objects.get(individual=individual)
        self.assertEqual(sample.sample_id, "SAMPLE-RENAMED")
