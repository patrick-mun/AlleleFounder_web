"""Tests des rôles et de l'isolation HTTP des études."""

from allauth.account.models import EmailAddress
from allauth.mfa.models import Authenticator
from django.test import TestCase, override_settings
from django.urls import reverse

from allelefounder.accounts.access import DEVELOPER_PREVIEW_SESSION_KEY
from allelefounder.accounts.models import Membership, Organization, User
from allelefounder.studies.models import Family, Individual, Study, TargetVariant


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
            },
        )

        self.assertRedirects(
            target_response, reverse("studies:families", args=(study.public_id,))
        )
        self.assertEqual(first_family_response.status_code, 302)
        self.assertEqual(second_family_response.status_code, 302)
        self.assertEqual(individual_response.status_code, 302)
        self.assertTrue(TargetVariant.objects.filter(study=study).exists())
        self.assertEqual(study.families.count(), 2)
        individual = Individual.objects.get(study=study)
        self.assertEqual(individual.family, family)
        self.assertEqual(
            individual.clinical_status, Individual.ClinicalStatus.NOT_REPORTED
        )
