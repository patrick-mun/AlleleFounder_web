"""Tests des rôles et de l'isolation HTTP des sources."""

from allauth.account.models import EmailAddress
from allauth.mfa.models import Authenticator
from django.test import TestCase, override_settings
from django.urls import reverse

from allelefounder.accounts.models import Membership, Organization, User
from allelefounder.studies.models import Study


class EvidenceViewTests(TestCase):
    def _ready_user(self, email: str, organization: Organization, role: str) -> User:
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

    def _activate(self, user: User, organization: Organization) -> None:
        self.client.force_login(user)
        session = self.client.session
        session["active_organization"] = str(organization.public_id)
        session.save()

    def setUp(self) -> None:
        self.organization = Organization.objects.create(name="Laboratoire Alpha")
        self.other_organization = Organization.objects.create(name="Laboratoire Beta")
        self.analyst = self._ready_user(
            "analyst@example.test", self.organization, Membership.Role.ANALYST
        )
        self.reader = self._ready_user(
            "reader@example.test", self.organization, Membership.Role.READER
        )
        self.study = Study.objects.create(
            organization=self.organization,
            created_by=self.analyst,
            code="SYNTH-01",
            name="Étude synthétique",
            assembly=Study.Assembly.GRCH38,
        )
        self.hidden = Study.objects.create(
            organization=self.other_organization,
            created_by=self.analyst,
            code="HIDDEN-01",
            name="Étude cachée",
            assembly=Study.Assembly.GRCH38,
        )

    def test_sources_and_genotypes_hide_another_organization(self) -> None:
        self._activate(self.analyst, self.organization)

        source_response = self.client.get(
            reverse("evidence:sources", args=(self.hidden.public_id,))
        )
        genotype_response = self.client.get(
            reverse("evidence:genotypes", args=(self.hidden.public_id,))
        )

        self.assertEqual(source_response.status_code, 404)
        self.assertEqual(genotype_response.status_code, 404)

    @override_settings(EVIDENCE_UPLOAD_ENABLED=True)
    def test_reader_can_view_but_cannot_upload(self) -> None:
        self._activate(self.reader, self.organization)

        page = self.client.get(
            reverse("evidence:sources", args=(self.study.public_id,))
        )
        genotype_page = self.client.get(
            reverse("evidence:genotypes", args=(self.study.public_id,))
        )
        upload = self.client.post(
            reverse("evidence:upload", args=(self.study.public_id,)),
            {"revision": self.study.revision},
        )

        self.assertContains(page, "Sources des individus")
        self.assertContains(page, reverse("guides-app:sources"))
        self.assertContains(genotype_page, reverse("guides-app:genotypes"))
        self.assertRedirects(
            upload, reverse("permission-denied"), target_status_code=403
        )
