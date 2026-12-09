"""Tests HTTP de la sélection d'une source depuis le poste utilisateur."""

import tempfile

from allauth.account.models import EmailAddress
from allauth.mfa.models import Authenticator
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from allelefounder.accounts.models import Membership, Organization, User
from allelefounder.evidence.models import (
    IndividualSource,
    SampleSourceAssignment,
    SourceFile,
)
from allelefounder.studies.models import (
    BiologicalSample,
    Family,
    SampleExternalIdentifier,
    Study,
)

SYNTHETIC_ACPA = (
    b"# Array Type Name: CytoScan 750K Accel Array\n"
    b"# UCSC Genomic Version: hg38\n"
    b"Probe Set ID\tForward Strand Base Calls\tdbSNP RS ID\tChromosome\t"
    b"Chromosomal Position\n"
    b"probe-001\tAA\trs000001\t1\t123\n"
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

        self.assertContains(response, "Rapprochement fichier–échantillon")
        self.assertContains(response, reverse("guides-app:sources"))
        self.assertContains(response, "Dépôt groupé")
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
        assignment = SampleSourceAssignment.objects.select_related("sample").get(
            is_active=True
        )
        self.assertEqual(
            assignment.status,
            SampleSourceAssignment.Status.PENDING_CONFIRMATION,
        )
        self.assertEqual(assignment.sample.sample_id, "SAMPLE-01")
        self.assertFalse(IndividualSource.objects.exists())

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

    def test_batch_upload_and_human_confirmation(self) -> None:
        individual = self.family.individuals.create(
            study=self.study,
            individual_code="IND-BATCH",
            sample_id="SAMPLE-BATCH",
            group_label="GROUP-A",
        )
        sample = BiologicalSample.objects.create(
            organization=self.organization,
            study=self.study,
            individual=individual,
            sample_id=individual.sample_id,
        )
        SampleExternalIdentifier.objects.create(
            organization=self.organization,
            study=self.study,
            sample=sample,
            identifier_type=SampleExternalIdentifier.IdentifierType.LAB_SAMPLE,
            issuer="Laboratoire synthétique",
            value="LAB-BATCH",
            recorded_by=self.analyst,
        )
        self._activate(self.analyst, self.organization)
        uploads = [
            SimpleUploadedFile(
                "LAB-BATCH.tsv",
                b"sample\tmarker\nA\trs1\n",
                content_type="text/tab-separated-values",
            ),
            SimpleUploadedFile(
                "unmatched.tsv",
                b"sample\tmarker\nB\trs2\n",
                content_type="text/tab-separated-values",
            ),
        ]
        with (
            tempfile.TemporaryDirectory() as root,
            override_settings(
                EVIDENCE_STORAGE_ROOT=root,
                EVIDENCE_SCANNER_MODE="simulated-clean",
            ),
        ):
            uploaded = self.client.post(
                reverse("evidence:source-batch-upload", args=(self.study.public_id,)),
                {"revision": self.study.revision, "files": uploads},
            )

        self.assertRedirects(
            uploaded,
            reverse("evidence:sources", args=(self.study.public_id,)),
        )
        self.assertEqual(SampleSourceAssignment.objects.count(), 2)
        proposed = SampleSourceAssignment.objects.get(
            source_file__original_name="LAB-BATCH.tsv"
        )
        unmatched = SampleSourceAssignment.objects.get(
            source_file__original_name="unmatched.tsv"
        )
        self.assertEqual(
            proposed.status,
            SampleSourceAssignment.Status.PENDING_CONFIRMATION,
        )
        self.assertEqual(unmatched.status, SampleSourceAssignment.Status.UNASSIGNED)
        self.assertFalse(IndividualSource.objects.exists())
        self.study.refresh_from_db()

        confirmed = self.client.post(
            reverse(
                "evidence:assignment-confirm",
                args=(self.study.public_id, proposed.public_id),
            ),
            {"revision": self.study.revision, "sample": sample.pk},
        )

        self.assertRedirects(
            confirmed,
            reverse("evidence:sources", args=(self.study.public_id,)),
        )
        proposed.refresh_from_db()
        self.assertEqual(proposed.status, SampleSourceAssignment.Status.CONFIRMED)
        self.assertTrue(
            IndividualSource.objects.filter(
                individual=individual, is_active=True
            ).exists()
        )

    def test_assignment_actions_hide_another_organization(self) -> None:
        hidden_family = Family.objects.create(
            study=self.hidden,
            family_code="HIDDEN-FAM-ASSIGNMENT",
        )
        hidden_individual = hidden_family.individuals.create(
            study=self.hidden,
            individual_code="HIDDEN-IND-ASSIGNMENT",
            sample_id="HIDDEN-SAMPLE-ASSIGNMENT",
            group_label="HIDDEN-GROUP",
        )
        hidden_sample = BiologicalSample.objects.create(
            organization=self.other_organization,
            study=self.hidden,
            individual=hidden_individual,
            sample_id=hidden_individual.sample_id,
        )
        hidden_source = SourceFile.objects.create(
            organization=self.other_organization,
            study=self.hidden,
            original_name="hidden.tsv",
            storage_key="hidden/source",
            sha256="f" * 64,
            size_bytes=42,
            status=SourceFile.Status.VALIDATED,
            scan_status=SourceFile.ScanStatus.SIMULATED_CLEAN,
            registered_by=self.analyst,
        )
        hidden_assignment = SampleSourceAssignment.objects.create(
            organization=self.other_organization,
            study=self.hidden,
            sample=hidden_sample,
            source_file=hidden_source,
            status=SampleSourceAssignment.Status.PENDING_CONFIRMATION,
            assignment_method=SampleSourceAssignment.AssignmentMethod.MANUAL,
            proposed_by=self.analyst,
        )
        self._activate(self.analyst, self.organization)

        response = self.client.post(
            reverse(
                "evidence:assignment-confirm",
                args=(self.study.public_id, hidden_assignment.public_id),
            ),
            {"revision": self.study.revision, "sample": hidden_sample.pk},
        )
        qualification = self.client.post(
            reverse(
                "evidence:assignment-qualify",
                args=(self.study.public_id, hidden_assignment.public_id),
            ),
            {"revision": self.study.revision},
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(qualification.status_code, 404)
        hidden_assignment.refresh_from_db()
        self.assertEqual(
            hidden_assignment.status,
            SampleSourceAssignment.Status.PENDING_CONFIRMATION,
        )

    def test_analyst_qualifies_confirmed_source_from_matching_table(self) -> None:
        individual = self.family.individuals.create(
            study=self.study,
            individual_code="IND-QUALIFIED",
            sample_id="SAMPLE-QUALIFIED",
            group_label="GROUP-A",
        )
        sample = BiologicalSample.objects.create(
            organization=self.organization,
            study=self.study,
            individual=individual,
            sample_id=individual.sample_id,
        )
        self._activate(self.analyst, self.organization)
        with (
            tempfile.TemporaryDirectory() as root,
            override_settings(
                EVIDENCE_STORAGE_ROOT=root,
                EVIDENCE_SCANNER_MODE="simulated-clean",
            ),
        ):
            self.client.post(
                reverse("evidence:source-batch-upload", args=(self.study.public_id,)),
                {
                    "revision": self.study.revision,
                    "files": SimpleUploadedFile(
                        "qualified.txt",
                        SYNTHETIC_ACPA,
                        content_type="text/plain",
                    ),
                },
            )
            assignment = SampleSourceAssignment.objects.get(is_active=True)
            self.study.refresh_from_db()
            self.client.post(
                reverse(
                    "evidence:assignment-confirm",
                    args=(self.study.public_id, assignment.public_id),
                ),
                {"revision": self.study.revision, "sample": sample.pk},
            )
            self.study.refresh_from_db()
            qualified = self.client.post(
                reverse(
                    "evidence:assignment-qualify",
                    args=(self.study.public_id, assignment.public_id),
                ),
                {"revision": self.study.revision},
                follow=True,
            )

        assignment.source_file.refresh_from_db()
        self.assertContains(qualified, "La source ACPA est acceptée")
        self.assertContains(qualified, "Accepté pour un instantané")
        self.assertContains(qualified, "Qualifier le contenu ACPA", count=0)
        self.assertTrue(assignment.source_file.is_accepted_for_snapshot)
