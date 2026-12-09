"""Tests des rôles et de l'isolation HTTP des études."""

import tempfile

from allauth.account.models import EmailAddress
from allauth.mfa.models import Authenticator
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from allelefounder.accounts.access import DEVELOPER_PREVIEW_SESSION_KEY
from allelefounder.accounts.models import Membership, Organization, User
from allelefounder.studies.models import (
    AnalyticalGroup,
    BiologicalSample,
    Family,
    Individual,
    Study,
    TargetVariant,
)


class StudyViewTests(TestCase):
    def _ready_user(self, *, email: str, organization: Organization, role: str) -> User:
        user = User.objects.create_user(email, "long-test-password-2026")
        EmailAddress.objects.create(
            user=user, email=user.email, verified=True, primary=True
        )
        Authenticator.objects.create(
            user=user,
            type=Authenticator.Type.TOTP,
            data={"secret": "synthetic-encrypted-secret"},
        )
        Membership.objects.create(user=user, organization=organization, role=role)
        return user

    def setUp(self) -> None:
        self.organization = Organization.objects.create(name="Laboratoire Alpha")
        self.other_organization = Organization.objects.create(name="Laboratoire Beta")
        self.analyst = self._ready_user(
            email="analyst@example.test",
            organization=self.organization,
            role=Membership.Role.ANALYST,
        )
        self.reader = self._ready_user(
            email="reader@example.test",
            organization=self.organization,
            role=Membership.Role.READER,
        )
        self.other_study = Study.objects.create(
            organization=self.other_organization,
            created_by=self.analyst,
            code="HIDDEN-01",
            name="Étude non accessible",
            assembly=Study.Assembly.GRCH38,
        )

    def _activate(self, user: User, organization: Organization) -> None:
        self.client.force_login(user)
        session = self.client.session
        session["active_organization"] = str(organization.public_id)
        session.save()

    def test_list_and_detail_do_not_reveal_another_organization(self) -> None:
        self._activate(self.analyst, self.organization)

        listing = self.client.get(reverse("studies:list"), {"q": "HIDDEN"})
        detail = self.client.get(
            reverse("studies:detail", args=(self.other_study.public_id,))
        )

        self.assertNotContains(listing, "Étude non accessible")
        self.assertEqual(detail.status_code, 404)

    def test_reader_can_view_but_cannot_create_or_update(self) -> None:
        visible = Study.objects.create(
            organization=self.organization,
            created_by=self.analyst,
            code="SYNTH-01",
            name="Étude synthétique",
            assembly=Study.Assembly.GRCH38,
        )
        self._activate(self.reader, self.organization)

        listing = self.client.get(reverse("studies:list"))
        creation = self.client.get(reverse("studies:create"))
        update = self.client.post(
            reverse("studies:context", args=(visible.public_id,)),
            {
                "revision": visible.revision,
                "code": visible.code,
                "name": "Nom modifié",
                "assembly": visible.assembly,
            },
        )

        self.assertContains(listing, visible.name)
        self.assertRedirects(
            creation, reverse("permission-denied"), target_status_code=403
        )
        self.assertRedirects(
            update, reverse("permission-denied"), target_status_code=403
        )
        visible.refresh_from_db()
        self.assertEqual(visible.name, "Étude synthétique")

    def test_study_steps_link_to_their_contextual_guides(self) -> None:
        study = Study.objects.create(
            organization=self.organization,
            created_by=self.analyst,
            code="SYNTH-HELP",
            name="Étude d’aide synthétique",
            assembly=Study.Assembly.GRCH38,
        )
        self._activate(self.reader, self.organization)

        pages_and_guides = (
            (
                reverse("studies:context", args=(study.public_id,)),
                reverse("guides-app:study-context"),
            ),
            (
                reverse("studies:target", args=(study.public_id,)),
                reverse("guides-app:target-variant"),
            ),
            (
                reverse("studies:families", args=(study.public_id,)),
                reverse("guides-app:families"),
            ),
            (
                reverse("studies:groups", args=(study.public_id,)),
                reverse("guides-app:groups"),
            ),
        )

        for page_url, guide_url in pages_and_guides:
            with self.subTest(page_url=page_url):
                response = self.client.get(page_url)
                self.assertContains(response, guide_url)

    def test_study_summary_links_to_help_before_a_step_is_opened(self) -> None:
        study = Study.objects.create(
            organization=self.organization,
            created_by=self.analyst,
            code="SYNTH-UPSTREAM-HELP",
            name="Étude avec aide en amont",
            assembly=Study.Assembly.GRCH38,
        )
        self._activate(self.reader, self.organization)

        response = self.client.get(reverse("studies:detail", args=(study.public_id,)))

        self.assertContains(response, reverse("guides-app:index"))
        self.assertContains(response, "Aide pour préparer cette étude")

    def test_admin_can_create_while_reviewer_is_read_only(self) -> None:
        admin = self._ready_user(
            email="admin@example.test",
            organization=self.organization,
            role=Membership.Role.ADMIN,
        )
        reviewer = self._ready_user(
            email="reviewer@example.test",
            organization=self.organization,
            role=Membership.Role.REVIEWER,
        )

        self._activate(admin, self.organization)
        admin_response = self.client.get(reverse("studies:create"))
        self._activate(reviewer, self.organization)
        reviewer_response = self.client.get(reverse("studies:create"))

        self.assertEqual(admin_response.status_code, 200)
        self.assertRedirects(
            reviewer_response,
            reverse("permission-denied"),
            target_status_code=403,
        )

    def test_analyst_can_confirm_and_delete_an_empty_family(self) -> None:
        study = Study.objects.create(
            organization=self.organization,
            created_by=self.analyst,
            code="SYNTH-DELETE",
            name="Étude avec erreur de famille",
            assembly=Study.Assembly.GRCH38,
        )
        family = Family.objects.create(study=study, family_code="FAM-ERROR")
        self._activate(self.analyst, self.organization)
        url = reverse("studies:family-delete", args=(study.public_id, family.public_id))

        confirmation = self.client.get(url)
        response = self.client.post(url, {"revision": study.revision})

        self.assertContains(confirmation, "Confirmer la suppression")
        self.assertRedirects(
            response, reverse("studies:families", args=(study.public_id,))
        )
        self.assertFalse(Family.objects.filter(pk=family.pk).exists())

    def test_reader_cannot_open_family_deletion(self) -> None:
        study = Study.objects.create(
            organization=self.organization,
            created_by=self.analyst,
            code="SYNTH-READONLY",
            name="Étude en lecture seule",
            assembly=Study.Assembly.GRCH38,
        )
        family = Family.objects.create(study=study, family_code="FAM-01")
        self._activate(self.reader, self.organization)

        response = self.client.get(
            reverse("studies:family-delete", args=(study.public_id, family.public_id))
        )

        self.assertRedirects(
            response, reverse("permission-denied"), target_status_code=403
        )

    def test_family_delete_refuses_members_and_another_organization(self) -> None:
        study = Study.objects.create(
            organization=self.organization,
            created_by=self.analyst,
            code="SYNTH-PROTECT",
            name="Étude protégée",
            assembly=Study.Assembly.GRCH38,
        )
        family = Family.objects.create(study=study, family_code="FAM-01")
        Individual.objects.create(
            study=study,
            family=family,
            individual_code="IND-01",
            sample_id="SAMPLE-01",
            group_label="GROUP-A",
        )
        hidden_family = Family.objects.create(
            study=self.other_study, family_code="HIDDEN-FAM"
        )
        self._activate(self.analyst, self.organization)

        protected = self.client.post(
            reverse("studies:family-delete", args=(study.public_id, family.public_id)),
            {"revision": study.revision},
        )
        hidden = self.client.get(
            reverse(
                "studies:family-delete",
                args=(self.other_study.public_id, hidden_family.public_id),
            )
        )

        self.assertEqual(protected.status_code, 409)
        self.assertContains(protected, "contient déjà des individus", status_code=409)
        self.assertTrue(Family.objects.filter(pk=family.pk).exists())
        self.assertEqual(hidden.status_code, 404)

    @override_settings(
        DEVELOPER_PREVIEW_ENABLED=True,
        DEVELOPER_PREVIEW_WRITE_ENABLED=True,
    )
    def test_writable_developer_preview_can_create_study(self) -> None:
        superuser = User.objects.create_superuser(
            "platform@example.test", "long-test-password-2026"
        )
        self.client.force_login(superuser)
        session = self.client.session
        session[DEVELOPER_PREVIEW_SESSION_KEY] = {
            "organization": str(self.organization.public_id),
            "role": Membership.Role.ANALYST,
        }
        session.save()

        response = self.client.post(
            reverse("studies:create"),
            {
                "code": "DEV-SYNTH-01",
                "name": "Étude créée en simulation",
                "assembly": Study.Assembly.GRCH38,
                "description": "Données synthétiques locales.",
                "internal_reference": "",
                "functional_owner": "",
            },
        )

        study = Study.objects.get(organization=self.organization, code="DEV-SYNTH-01")
        self.assertRedirects(
            response, reverse("studies:target", args=(study.public_id,))
        )
        self.assertEqual(study.created_by, superuser)

    def test_analyst_can_create_study_and_reach_target_step(self) -> None:
        self._activate(self.analyst, self.organization)

        response = self.client.post(
            reverse("studies:create"),
            {
                "code": "SYNTH-01",
                "name": "Étude synthétique",
                "assembly": Study.Assembly.GRCH38,
                "description": "Aucune donnée réelle.",
                "internal_reference": "",
                "functional_owner": "",
            },
        )

        study = Study.objects.get(organization=self.organization, code="SYNTH-01")
        self.assertRedirects(
            response, reverse("studies:target", args=(study.public_id,))
        )

    def test_stale_context_submission_returns_conflict(self) -> None:
        study = Study.objects.create(
            organization=self.organization,
            created_by=self.analyst,
            code="SYNTH-01",
            name="Étude synthétique",
            assembly=Study.Assembly.GRCH38,
            revision=2,
        )
        self._activate(self.analyst, self.organization)

        response = self.client.post(
            reverse("studies:context", args=(study.public_id,)),
            {
                "revision": 1,
                "code": study.code,
                "name": study.name,
                "assembly": study.assembly,
                "description": "Modification obsolète",
                "internal_reference": "",
                "functional_owner": "",
            },
        )

        self.assertEqual(response.status_code, 409)
        self.assertContains(response, "modifié dans une autre session", status_code=409)

    def test_context_update_continues_to_target_step(self) -> None:
        study = Study.objects.create(
            organization=self.organization,
            created_by=self.analyst,
            code="SYNTH-FLOW",
            name="Étude au parcours linéaire",
            assembly=Study.Assembly.GRCH38,
        )
        self._activate(self.analyst, self.organization)

        response = self.client.post(
            reverse("studies:context", args=(study.public_id,)),
            {
                "revision": study.revision,
                "code": study.code,
                "name": study.name,
                "assembly": study.assembly,
                "description": "Préparation synthétique.",
                "internal_reference": "",
                "functional_owner": "",
            },
        )

        self.assertRedirects(
            response, reverse("studies:target", args=(study.public_id,))
        )

    def test_families_page_continues_to_groups_step(self) -> None:
        study = Study.objects.create(
            organization=self.organization,
            created_by=self.analyst,
            code="SYNTH-NEXT",
            name="Étude avec étape suivante",
            assembly=Study.Assembly.GRCH38,
        )
        self._activate(self.reader, self.organization)

        response = self.client.get(reverse("studies:families", args=(study.public_id,)))

        self.assertContains(
            response, reverse("studies:groups", args=(study.public_id,))
        )
        self.assertContains(response, "Continuer vers les groupes")

    def test_analyst_creates_and_approves_explicit_group(self) -> None:
        study = Study.objects.create(
            organization=self.organization,
            created_by=self.analyst,
            code="SYNTH-GROUP",
            name="Étude avec groupe",
            assembly=Study.Assembly.GRCH38,
        )
        family = Family.objects.create(study=study, family_code="FAM-01")
        individual = Individual.objects.create(
            study=study,
            family=family,
            individual_code="IND-01",
            sample_id="SAMPLE-01",
            group_label="GROUP-A",
        )
        sample = BiologicalSample.objects.create(
            organization=self.organization,
            study=study,
            individual=individual,
            sample_id=individual.sample_id,
        )
        self._activate(self.analyst, self.organization)

        created = self.client.post(
            reverse("studies:group-create", args=(study.public_id,)),
            {
                "revision": study.revision,
                "group_code": "GROUP-A",
                "label": "Familles étudiées",
                "role": AnalyticalGroup.Role.STUDIED,
                "samples": [sample.pk],
            },
        )
        group = AnalyticalGroup.objects.get(study=study)
        study.refresh_from_db()
        approved = self.client.post(
            reverse(
                "studies:group-approve",
                args=(study.public_id, group.public_id),
            ),
            {"revision": study.revision},
        )

        self.assertRedirects(
            created,
            reverse(
                "studies:group-detail",
                args=(study.public_id, group.public_id),
            ),
        )
        self.assertEqual(approved.status_code, 302)
        group.refresh_from_db()
        self.assertEqual(group.status, AnalyticalGroup.Status.APPROVED)
        self.assertEqual(group.memberships.get().sample, sample)

    def test_group_routes_are_isolated_between_organizations(self) -> None:
        hidden_group = AnalyticalGroup.objects.create(
            organization=self.other_organization,
            study=self.other_study,
            group_code="HIDDEN",
            label="Groupe masqué",
            role=AnalyticalGroup.Role.DESCRIPTIVE,
            created_by=self.analyst,
        )
        self._activate(self.analyst, self.organization)

        response = self.client.get(
            reverse(
                "studies:group-detail",
                args=(self.other_study.public_id, hidden_group.public_id),
            )
        )

        self.assertEqual(response.status_code, 404)

    def test_analyst_imports_synthetic_controls_from_csv(self) -> None:
        study = Study.objects.create(
            organization=self.organization,
            created_by=self.analyst,
            code="SYNTH-CONTROLS",
            name="Étude avec témoins",
            assembly=Study.Assembly.GRCH38,
        )
        group = AnalyticalGroup.objects.create(
            organization=self.organization,
            study=study,
            group_code="CONTROL",
            label="Témoins synthétiques",
            role=AnalyticalGroup.Role.INDEPENDENT_CONTROL,
            created_by=self.analyst,
        )
        registry = SimpleUploadedFile(
            "controls.csv",
            b"FID,IID,SAMPLE_ID\nCTRL-01,CTRL-01,CTRL-S01\n",
            content_type="text/csv",
        )
        self._activate(self.analyst, self.organization)

        response = self.client.post(
            reverse(
                "studies:group-import-controls",
                args=(study.public_id, group.public_id),
            ),
            {"revision": study.revision, "registry": registry},
        )

        self.assertRedirects(
            response,
            reverse(
                "studies:group-detail",
                args=(study.public_id, group.public_id),
            ),
        )
        imported = Individual.objects.get(study=study)
        self.assertEqual(imported.group_label, "CONTROL")
        self.assertEqual(group.memberships.get().sample.individual, imported)

    def test_analyst_prepares_target_two_families_and_individual(self) -> None:
        study = Study.objects.create(
            organization=self.organization,
            created_by=self.analyst,
            code="SYNTH-01",
            name="Étude synthétique",
            assembly=Study.Assembly.GRCH38,
        )
        self._activate(self.analyst, self.organization)

        target_response = self.client.post(
            reverse("studies:target", args=(study.public_id,)),
            {
                "revision": 1,
                "gene": "GENE1",
                "chromosome": 1,
                "position_bp": 12345,
                "ref": "A",
                "alt": "G",
                "transcript": "NM_000001.1",
                "hgvs_c": "c.123A>G",
                "hgvs_p": "p.Lys41Arg",
                "project_variant_id": "VAR-01",
                "rsid": "rs12345",
                "validation_status": TargetVariant.ValidationStatus.CONFIRMED,
                "validation_method": TargetVariant.ValidationMethod.TAQMAN,
                "validation_method_details": "",
                "validated_at": "2026-12-08T10:00",
                "validation_reference": "SYNTHETIC-REPORT-01",
                "reference_source": "",
                "reference_confirmed_at": "",
                "annotation_source": "",
                "annotation_confirmed_at": "",
            },
        )
        study.refresh_from_db()
        first_family_response = self.client.post(
            reverse("studies:family-create", args=(study.public_id,)),
            {"revision": study.revision, "family_code": "FAM-01", "label": ""},
        )
        study.refresh_from_db()
        second_family_response = self.client.post(
            reverse("studies:family-create", args=(study.public_id,)),
            {"revision": study.revision, "family_code": "FAM-02", "label": ""},
        )
        study.refresh_from_db()
        family = Family.objects.get(study=study, family_code="FAM-01")
        with tempfile.TemporaryDirectory() as root:
            upload = SimpleUploadedFile(
                "SAMPLE-01.tsv",
                b"sample\tmarker\nSAMPLE-01\trs1\n",
                content_type="text/tab-separated-values",
            )
            with override_settings(
                EVIDENCE_STORAGE_ROOT=root,
                EVIDENCE_SCANNER_MODE="simulated-clean",
            ):
                individual_response = self.client.post(
                    reverse(
                        "studies:individual-create",
                        args=(study.public_id, family.public_id),
                    ),
                    {
                        "revision": study.revision,
                        "individual_code": "IND-01",
                        "sample_id": "SAMPLE-01",
                        "father": "",
                        "mother": "",
                        "sex": Individual.Sex.UNKNOWN,
                        "clinical_status": Individual.ClinicalStatus.NOT_REPORTED,
                        "group_label": "GROUP-A",
                        "array_batch": "",
                        "notes_code": "",
                        "include_genomewide": "on",
                        "include_target_chromosome": "on",
                        "source_file": upload,
                    },
                )

        self.assertRedirects(
            target_response, reverse("studies:families", args=(study.public_id,))
        )
        self.assertEqual(first_family_response.status_code, 302)
        self.assertEqual(second_family_response.status_code, 302)
        self.assertEqual(individual_response.status_code, 302)
        self.assertTrue(TargetVariant.objects.filter(study=study).exists())
        target = TargetVariant.objects.get(study=study)
        self.assertTrue(target.is_validation_complete)
        self.assertEqual(target.reference_source, "")
        self.assertEqual(target.annotation_source, "")
        self.assertEqual(study.families.count(), 2)
        individual = Individual.objects.get(study=study)
        self.assertEqual(individual.family, family)
        self.assertEqual(
            individual.clinical_status, Individual.ClinicalStatus.NOT_REPORTED
        )
