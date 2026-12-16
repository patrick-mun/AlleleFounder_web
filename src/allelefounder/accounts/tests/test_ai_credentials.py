"""Tests de la connexion OpenAI personnelle, sans appel réseau réel."""

from io import BytesIO
from unittest.mock import patch

from allauth.account.models import EmailAddress
from allauth.mfa.models import Authenticator
from django.test import TestCase, override_settings
from django.urls import reverse

from allelefounder.accounts.ai_credentials import decrypt_api_key, encrypt_api_key
from allelefounder.accounts.models import (
    AuditEvent,
    Membership,
    Organization,
    PersonalOpenAICredential,
    User,
)
from allelefounder.accounts.openai_connector import (
    OpenAIConnectionResult,
    check_openai_connection,
)
from allelefounder.studies.models import Study


class PersonalOpenAICredentialTests(TestCase):
    def setUp(self) -> None:
        self.organization = Organization.objects.create(name="Laboratoire Alpha")
        self.user = User.objects.create_user(
            "analyst@example.test", "long-test-password-2026"
        )
        EmailAddress.objects.create(
            user=self.user,
            email=self.user.email,
            verified=True,
            primary=True,
        )
        Authenticator.objects.create(
            user=self.user,
            type=Authenticator.Type.TOTP,
            data={"secret": "synthetic-encrypted-secret"},
        )
        Membership.objects.create(
            user=self.user,
            organization=self.organization,
            role=Membership.Role.ANALYST,
        )
        self.client.force_login(self.user)
        session = self.client.session
        session["active_organization"] = str(self.organization.public_id)
        session.save()

    @patch(
        "allelefounder.accounts.ai_credentials.check_openai_connection",
        return_value=OpenAIConnectionResult(
            outcome="VERIFIED",
            message="La connexion OpenAI personnelle est vérifiée.",
        ),
    )
    def test_verified_key_is_encrypted_and_never_returned(
        self, mocked_connection
    ) -> None:
        raw_key = "sk-synthetic-personal-key-1234567890"
        with patch(
            "allauth.account.internal.flows.reauthentication."
            "is_reauthentication_required",
            return_value=False,
        ):
            response = self.client.post(
                reverse("accounts:verify-openai-credential"),
                {
                    "api_key": raw_key,
                    "project_id": "proj_synthetic",
                    "next": reverse("accounts:profile"),
                },
            )

        self.assertRedirects(response, reverse("accounts:profile"))
        credential = PersonalOpenAICredential.objects.get(user=self.user)
        self.assertNotIn(raw_key, credential.encrypted_api_key)
        self.assertEqual(decrypt_api_key(credential), raw_key)
        self.assertEqual(credential.key_hint, "7890")
        self.assertEqual(credential.status, PersonalOpenAICredential.Status.VERIFIED)
        self.assertNotContains(response, raw_key, status_code=302)
        mocked_connection.assert_called_once_with(
            api_key=raw_key,
            project_id="proj_synthetic",
        )

    @patch(
        "allelefounder.accounts.ai_credentials.check_openai_connection",
        return_value=OpenAIConnectionResult(
            outcome="INVALID",
            message="La clé ou le projet a été refusé par OpenAI.",
        ),
    )
    def test_refused_new_key_is_not_stored(self, _mocked_connection) -> None:
        with patch(
            "allauth.account.internal.flows.reauthentication."
            "is_reauthentication_required",
            return_value=False,
        ):
            response = self.client.post(
                reverse("accounts:verify-openai-credential"),
                {
                    "api_key": "sk-synthetic-refused-key-1234567890",
                    "project_id": "",
                },
            )

        self.assertRedirects(response, reverse("accounts:profile"))
        self.assertFalse(
            PersonalOpenAICredential.objects.filter(user=self.user).exists()
        )
        self.assertTrue(
            AuditEvent.objects.filter(
                actor=self.user,
                action="personal_openai_credential.checked",
                outcome="INVALID",
            ).exists()
        )

    def test_context_displays_compact_popover_without_exposing_key(self) -> None:
        raw_key = "sk-synthetic-personal-key-1234567890"
        PersonalOpenAICredential.objects.create(
            user=self.user,
            encrypted_api_key=encrypt_api_key(raw_key),
            key_hint="7890",
            project_id="proj_synthetic",
            status=PersonalOpenAICredential.Status.VERIFIED,
        )
        study = Study.objects.create(
            organization=self.organization,
            created_by=self.user,
            code="SYNTH-AI",
            name="Connexion personnelle synthétique",
            assembly=Study.Assembly.GRCH38,
        )

        response = self.client.get(reverse("studies:context", args=(study.public_id,)))

        self.assertContains(response, 'popovertarget="openai-connection-popover"')
        self.assertContains(response, "IA personnelle vérifiée")
        self.assertContains(response, "•••• 7890")
        self.assertContains(response, 'type="password"')
        self.assertNotContains(response, raw_key)

    def test_user_can_delete_only_their_personal_connection(self) -> None:
        credential = PersonalOpenAICredential.objects.create(
            user=self.user,
            encrypted_api_key=encrypt_api_key("sk-synthetic-personal-key-1234567890"),
            key_hint="7890",
            status=PersonalOpenAICredential.Status.VERIFIED,
        )
        with patch(
            "allauth.account.internal.flows.reauthentication."
            "is_reauthentication_required",
            return_value=False,
        ):
            response = self.client.post(
                reverse("accounts:remove-openai-credential"),
                {"next": reverse("accounts:profile")},
            )

        self.assertRedirects(response, reverse("accounts:profile"))
        self.assertFalse(
            PersonalOpenAICredential.objects.filter(pk=credential.pk).exists()
        )


class OpenAIConnectorTests(TestCase):
    @override_settings(OPENAI_CONNECTION_TIMEOUT_SECONDS=3)
    @patch("allelefounder.accounts.openai_connector.urlopen")
    def test_connection_check_uses_fixed_endpoint_and_server_headers(
        self, mocked_urlopen
    ) -> None:
        mocked_urlopen.return_value = BytesIO(b"{}")

        result = check_openai_connection(
            api_key="sk-synthetic-personal-key-1234567890",
            project_id="proj_synthetic",
        )

        self.assertTrue(result.succeeded)
        request = mocked_urlopen.call_args.args[0]
        self.assertEqual(request.full_url, "https://api.openai.com/v1/models")
        self.assertEqual(
            request.get_header("Authorization"),
            "Bearer sk-synthetic-personal-key-1234567890",
        )
        self.assertEqual(request.get_header("Openai-project"), "proj_synthetic")
        self.assertEqual(mocked_urlopen.call_args.kwargs["timeout"], 3)
