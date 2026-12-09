"""Tests HTTP de la sélection d'une source depuis le poste utilisateur."""

import tempfile

from allauth.account.models import EmailAddress
from allauth.mfa.models import Authenticator
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from allelefounder.accounts.models import Membership, Organization, User
from allelefounder.evidence.models import IndividualSource
from allelefounder.studies.models import (
    BiologicalSample,
    Family,
    SampleExternalIdentifier,
    Study,
)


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
        self.family = Family.objects.create(study=self.study, family_code="FAM-01")
        self.hidden = Study.objects.create(
            organization=self.other_organization,
            created_by=self.analyst,
            code="HIDDEN-01",
            name="Étude cachée",
            assembly=Study.Assembly.GRCH38,
        )

    def test_evidence_pages_hide_another_organization(self) -> None:
        self._activate(self.analyst, self.organization)

        hidden_family = Family.objects.create(
            study=self.hidden, family_code="HIDDEN-FAM"
        )
        hidden_individual = hidden_family.individuals.create(
            study=self.hidden,
            individual_code="HIDDEN-IND",
            sample_id="HIDDEN-SAMPLE",
            group_label="HIDDEN-GROUP",
        )
        hidden_urls = (
            reverse("evidence:sources", args=(self.hidden.public_id,)),
            reverse("evidence:genotypes", args=(self.hidden.public_id,)),
            reverse(
                "evidence:genotype-edit",
                args=(self.hidden.public_id, hidden_individual.public_id),
            ),
            reverse(
                "studies:individual-edit",
                args=(
                    self.hidden.public_id,
                    hidden_family.public_id,
                    hidden_individual.public_id,
                ),
            ),
        )

        for url in hidden_urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 404)

    def test_reader_can_view_source_inventory(self) -> None:
        self._activate(self.reader, self.organization)

        response = self.client.get(
            reverse("evidence:sources", args=(self.study.public_id,))
        )

        self.assertContains(response, "Sources des individus")
        self.assertContains(response, reverse("guides-app:sources"))
        self.assertContains(response, "Sélection depuis l’ordinateur")
        self.assertContains(
            response, reverse("evidence:genotypes", args=(self.study.public_id,))
        )
        self.assertContains(response, "Continuer vers les génotypes")

    def test_analyst_selects_source_while_creating_individual(self) -> None:
        self._activate(self.analyst, self.organization)
        url = reverse(
            "studies:individual-create",
            args=(self.study.public_id, self.family.public_id),
        )
        upload = SimpleUploadedFile(
            "large-acpa.tsv",
            b"sample\tmarker\nSYNTH-01\trs1\n",
            content_type="text/tab-separated-values",
        )
        with (
            tempfile.TemporaryDirectory() as root,
            override_settings(
                EVIDENCE_STORAGE_ROOT=root,
                EVIDENCE_SCANNER_MODE="simulated-clean",
            ),
        ):
            page = self.client.get(url)
            response = self.client.post(
                url,
                {
                    "revision": self.study.revision,
                    "individual_code": "IND-01",
                    "sample_id": "SAMPLE-01",
                    "father": "",
                    "mother": "",
                    "sex": "UNKNOWN",
                    "clinical_status": "NOT_REPORTED",
                    "group_label": "GROUP-A",
                    "array_batch": "",
                    "notes_code": "",
                    "include_genomewide": "on",
                    "include_target_chromosome": "on",
                    "source_file": upload,
                },
            )

        self.assertContains(page, 'type="file"')
        self.assertRedirects(
            response, reverse("studies:families", args=(self.study.public_id,))
        )
        link = IndividualSource.objects.select_related("individual").get(is_active=True)
        self.assertEqual(link.individual.sample_id, "SAMPLE-01")

    def test_analyst_creates_sample_and_lab_reference_without_source(self) -> None:
        self._activate(self.analyst, self.organization)
        url = reverse(
            "studies:individual-create",
            args=(self.study.public_id, self.family.public_id),
        )

        page = self.client.get(url)
        response = self.client.post(
            url,
            {
                "revision": self.study.revision,
                "individual_code": "IND-NO-FILE",
                "sample_id": "SAMPLE-NO-FILE",
                "father": "",
                "mother": "",
                "sex": "UNKNOWN",
                "clinical_status": "NOT_REPORTED",
                "group_label": "GROUP-A",
                "array_batch": "",
                "notes_code": "",
                "include_genomewide": "on",
                "include_target_chromosome": "on",
                "external_identifier_type": "LAB_SAMPLE",
                "external_identifier_issuer": "Laboratoire synthétique",
                "external_identifier_value": "LAB-0042",
            },
        )

        self.assertContains(page, "Aucun fichier n’est requis")
        self.assertContains(page, "Fichier ACPA (facultatif)")
        self.assertRedirects(
            response, reverse("studies:families", args=(self.study.public_id,))
        )
        sample = BiologicalSample.objects.get(sample_id="SAMPLE-NO-FILE")
        identifier = SampleExternalIdentifier.objects.get(sample=sample)
        self.assertEqual(identifier.issuer, "Laboratoire synthétique")
        self.assertEqual(identifier.value, "LAB-0042")
        self.assertFalse(IndividualSource.objects.exists())
