"""Tests des services transactionnels et révisions."""

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase

from allelefounder.accounts.models import Organization, User
from allelefounder.studies.imports import parse_control_import
from allelefounder.studies.models import (
    AnalyticalGroup,
    BiologicalSample,
    Family,
    Individual,
    Study,
    StudyRevisionEvent,
)
from allelefounder.studies.selectors import control_group_labels
from allelefounder.studies.services import (
    StudyRevisionConflict,
    approve_analytical_group,
    create_analytical_group,
    create_analytical_group_version,
    create_individual,
    create_study,
    delete_empty_family,
    import_control_samples,
    update_analytical_group_draft,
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

    def test_control_labels_come_only_from_approved_explicit_groups(self) -> None:
        study = create_study(
            organization=self.organization,
            actor=self.user,
            values={
                "code": "SYNTH-GROUP",
                "name": "Étude synthétique",
                "assembly": Study.Assembly.GRCH38,
            },
        )
        family = Family.objects.create(study=study, family_code="CTRL-01")
        individual = create_individual(
            organization=self.organization,
            study=study,
            family=family,
            actor=self.user,
            expected_revision=study.revision,
            values={
                "individual_code": "CTRL-01",
                "sample_id": "CTRL-SAMPLE-01",
                "group_label": "CONTROL",
                "clinical_status": Individual.ClinicalStatus.AFFECTED,
            },
        )
        study.refresh_from_db()
        sample = BiologicalSample.objects.get(individual=individual)
        group = create_analytical_group(
            organization=self.organization,
            study=study,
            actor=self.user,
            expected_revision=study.revision,
            values={
                "group_code": "CONTROL",
                "label": "Témoins synthétiques indépendants",
                "role": AnalyticalGroup.Role.INDEPENDENT_CONTROL,
            },
            samples=(sample,),
        )

        self.assertEqual(control_group_labels(study), ())
        study.refresh_from_db()
        approve_analytical_group(
            organization=self.organization,
            study=study,
            group=group,
            actor=self.user,
            expected_revision=study.revision,
        )

        self.assertEqual(control_group_labels(study), ("CONTROL",))
        individual.refresh_from_db()
        self.assertEqual(individual.clinical_status, Individual.ClinicalStatus.AFFECTED)

    def test_approved_group_is_replaced_by_a_new_immutable_version(self) -> None:
        study = create_study(
            organization=self.organization,
            actor=self.user,
            values={
                "code": "SYNTH-VERSION",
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
        first = create_analytical_group(
            organization=self.organization,
            study=study,
            actor=self.user,
            expected_revision=study.revision,
            values={
                "group_code": "GROUP-A",
                "label": "Familles étudiées",
                "role": AnalyticalGroup.Role.STUDIED,
            },
            samples=(BiologicalSample.objects.get(individual=individual),),
        )
        study.refresh_from_db()
        approve_analytical_group(
            organization=self.organization,
            study=study,
            group=first,
            actor=self.user,
            expected_revision=study.revision,
        )
        study.refresh_from_db()
        second = create_analytical_group_version(
            organization=self.organization,
            study=study,
            group=first,
            actor=self.user,
            expected_revision=study.revision,
        )

        self.assertEqual(second.version, 2)
        self.assertEqual(second.memberships.count(), 1)
        study.refresh_from_db()
        with self.assertRaisesMessage(ValidationError, "ne peut plus être modifiée"):
            update_analytical_group_draft(
                organization=self.organization,
                study=study,
                group=first,
                actor=self.user,
                expected_revision=study.revision,
                values={"label": "Modification interdite"},
                samples=(),
            )
        approve_analytical_group(
            organization=self.organization,
            study=study,
            group=second,
            actor=self.user,
            expected_revision=study.revision,
        )
        first.refresh_from_db()
        self.assertEqual(first.status, AnalyticalGroup.Status.SUPERSEDED)

    def test_group_membership_rejects_another_study(self) -> None:
        first = create_study(
            organization=self.organization,
            actor=self.user,
            values={
                "code": "SYNTH-FIRST",
                "name": "Première étude",
                "assembly": Study.Assembly.GRCH38,
            },
        )
        second = create_study(
            organization=self.organization,
            actor=self.user,
            values={
                "code": "SYNTH-SECOND",
                "name": "Seconde étude",
                "assembly": Study.Assembly.GRCH38,
            },
        )
        family = Family.objects.create(study=second, family_code="FAM-02")
        individual = create_individual(
            organization=self.organization,
            study=second,
            family=family,
            actor=self.user,
            expected_revision=second.revision,
            values={
                "individual_code": "IND-02",
                "sample_id": "SAMPLE-02",
                "group_label": "CONTROL",
            },
        )

        with self.assertRaisesMessage(ValidationError, "cette étude"):
            create_analytical_group(
                organization=self.organization,
                study=first,
                actor=self.user,
                expected_revision=first.revision,
                values={
                    "group_code": "CONTROL",
                    "label": "Témoins",
                    "role": AnalyticalGroup.Role.INDEPENDENT_CONTROL,
                },
                samples=(BiologicalSample.objects.get(individual=individual),),
            )

        self.assertFalse(AnalyticalGroup.objects.filter(study=first).exists())

    def test_control_import_creates_unit_families_samples_and_memberships(self) -> None:
        study = create_study(
            organization=self.organization,
            actor=self.user,
            values={
                "code": "SYNTH-IMPORT",
                "name": "Étude synthétique",
                "assembly": Study.Assembly.GRCH38,
            },
        )
        group = create_analytical_group(
            organization=self.organization,
            study=study,
            actor=self.user,
            expected_revision=study.revision,
            values={
                "group_code": "CONTROL",
                "label": "Témoins synthétiques",
                "role": AnalyticalGroup.Role.INDEPENDENT_CONTROL,
            },
        )
        upload = SimpleUploadedFile(
            "controls.csv",
            (
                b"FID,IID,SAMPLE_ID,SEX,LAB_ISSUER,LAB_REFERENCE\n"
                b"CTRL-01,CTRL-01,CTRL-S01,FEMALE,LAB-SYNTH,LAB-001\n"
                b"CTRL-02,CTRL-02,CTRL-S02,MALE,,\n"
            ),
            content_type="text/csv",
        )
        rows = parse_control_import(upload)
        study.refresh_from_db()

        samples = import_control_samples(
            organization=self.organization,
            study=study,
            group=group,
            actor=self.user,
            expected_revision=study.revision,
            rows=rows,
        )

        self.assertEqual(len(samples), 2)
        self.assertEqual(group.memberships.count(), 2)
        self.assertEqual(study.families.count(), 2)
        self.assertTrue(
            all(family.individuals.count() == 1 for family in study.families.all())
        )
        imported = Individual.objects.get(study=study, sample_id="CTRL-S01")
        self.assertEqual(
            imported.clinical_status, Individual.ClinicalStatus.NOT_REPORTED
        )
        self.assertEqual(imported.group_label, "CONTROL")
        self.assertEqual(
            samples[0].external_identifiers.get().value,
            "LAB-001",
        )

    def test_control_import_rejects_clinical_or_genotype_columns(self) -> None:
        upload = SimpleUploadedFile(
            "controls.csv",
            b"FID,IID,SAMPLE_ID,CLINICAL_STATUS\nC1,C1,S1,UNAFFECTED\n",
            content_type="text/csv",
        )

        with self.assertRaisesMessage(ValidationError, "Colonnes non autorisées"):
            parse_control_import(upload)
