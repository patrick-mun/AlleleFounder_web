"""Tests des invariants familiaux et moléculaires."""

from datetime import UTC, datetime

from django.core.exceptions import ValidationError
from django.test import TestCase

from allelefounder.accounts.models import Organization, User
from allelefounder.studies.models import Family, Individual, Study, TargetVariant


class StudyModelTests(TestCase):
    def setUp(self) -> None:
        self.organization = Organization.objects.create(name="Laboratoire Alpha")
        self.user = User.objects.create_user(
            "owner@example.test", "long-test-password-2026"
        )
        self.study = Study.objects.create(
            organization=self.organization,
            created_by=self.user,
            code="SYNTH-01",
            name="Étude synthétique",
            assembly=Study.Assembly.GRCH38,
        )
        self.family = Family.objects.create(study=self.study, family_code="FAM-01")

    def test_target_rejects_non_autosomal_chromosome_and_equal_alleles(self) -> None:
        target = TargetVariant(
            study=self.study,
            assembly=self.study.assembly,
            gene="GENE1",
            chromosome=23,
            position_bp=100,
            ref="A",
            alt="A",
            transcript="NM_000001.1",
            hgvs_c="c.100A>G",
            project_variant_id="VAR-01",
        )

        with self.assertRaises(ValidationError) as context:
            target.full_clean()

        self.assertIn("chromosome", context.exception.message_dict)
        self.assertIn("alt", context.exception.message_dict)

    def test_confirmed_target_requires_method_and_date(self) -> None:
        target = TargetVariant(
            study=self.study,
            assembly=self.study.assembly,
            gene="GENE1",
            chromosome=1,
            position_bp=100,
            ref="A",
            alt="G",
            transcript="NM_000001.1",
            hgvs_c="c.100A>G",
            project_variant_id="VAR-01",
            validation_status=TargetVariant.ValidationStatus.CONFIRMED,
        )

        with self.assertRaises(ValidationError) as context:
            target.full_clean()

        self.assertIn("validation_method", context.exception.message_dict)
        self.assertIn("validated_at", context.exception.message_dict)

    def test_confirmed_target_accepts_internal_method_without_external_database(
        self,
    ) -> None:
        target = TargetVariant(
            study=self.study,
            assembly=self.study.assembly,
            gene="GENE1",
            chromosome=1,
            position_bp=100,
            ref="A",
            alt="G",
            transcript="NM_000001.1",
            hgvs_c="c.100A>G",
            project_variant_id="VAR-01",
            validation_status=TargetVariant.ValidationStatus.CONFIRMED,
            validation_method=TargetVariant.ValidationMethod.TAQMAN,
            validated_at=datetime(2026, 12, 8, tzinfo=UTC),
        )

        target.full_clean()

        self.assertTrue(target.is_validation_complete)

    def test_individual_rejects_parent_from_another_family(self) -> None:
        other_family = Family.objects.create(study=self.study, family_code="FAM-02")
        outsider = Individual.objects.create(
            study=self.study,
            family=other_family,
            individual_code="PARENT-01",
            sample_id="SAMPLE-PARENT-01",
            sex=Individual.Sex.MALE,
            group_label="GROUP-A",
        )
        child = Individual(
            study=self.study,
            family=self.family,
            individual_code="CHILD-01",
            sample_id="SAMPLE-CHILD-01",
            group_label="GROUP-A",
            father=outsider,
        )

        with self.assertRaises(ValidationError) as context:
            child.full_clean()

        self.assertIn("father", context.exception.message_dict)

    def test_individual_rejects_ancestry_cycle(self) -> None:
        parent = Individual.objects.create(
            study=self.study,
            family=self.family,
            individual_code="PARENT-01",
            sample_id="SAMPLE-PARENT-01",
            sex=Individual.Sex.MALE,
            group_label="GROUP-A",
        )
        child = Individual.objects.create(
            study=self.study,
            family=self.family,
            individual_code="CHILD-01",
            sample_id="SAMPLE-CHILD-01",
            group_label="GROUP-A",
            father=parent,
        )
        parent.father = child

        with self.assertRaises(ValidationError) as context:
            parent.full_clean()

        self.assertIn("father", context.exception.message_dict)
