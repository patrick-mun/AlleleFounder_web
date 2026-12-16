"""Tests des parcours visibles et de l'isolation des organisations."""

from unittest.mock import Mock, patch

from allauth.account.models import EmailAddress
from allauth.mfa.models import Authenticator
from django.core import mail
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse

from allelefounder.accounts.access import DEVELOPER_PREVIEW_SESSION_KEY
from allelefounder.accounts.adapters import PrivateAccountAdapter
from allelefounder.accounts.forms import InvitationAcceptanceForm
from allelefounder.accounts.models import (
    AccessRequest,
    Invitation,
    Membership,
    Organization,
    User,
)
from allelefounder.accounts.services import issue_invitation
from allelefounder.studies.models import Study


class AccountViewTests(TestCase):
    def _ready_user(
        self, email: str, organization: Organization, role: str
    ) -> tuple[User, Membership]:
        user = User.objects.create_user(email, "long-test-password-2026")
        EmailAddress.objects.create(
            user=user, email=user.email, verified=True, primary=True
        )
        Authenticator.objects.create(
            user=user,
            type=Authenticator.Type.TOTP,
            data={"secret": "synthetic-encrypted-secret"},
        )
        membership = Membership.objects.create(
            user=user, organization=organization, role=role
        )
        return user, membership

    def test_public_home_and_login_are_available(self) -> None:
        home = self.client.get(reverse("home"))
        login = self.client.get(reverse("account_login"))

        self.assertContains(home, "Explorer un possible effet fondateur")
        self.assertContains(home, reverse("accounts:access-request"))
        self.assertContains(home, "allelefounder-mark.svg")
        self.assertContains(home, "allelefounder-logo.svg")
        self.assertContains(
            home,
            f"{reverse('account_login')}?intro=1",
        )
        self.assertContains(login, "ALLELEFOUNDER")
        self.assertContains(login, "allelefounder-mark.svg")
        self.assertContains(login, "allelefounder-logo-inverse.svg")
        self.assertContains(login, "Application de génétique des populations")
        self.assertContains(login, "Ouvrir le guide d’utilisation")
        self.assertNotContains(login, "Bienvenue sur")
        self.assertNotContains(login, "is-auth-animation-pending")

    def test_public_login_intro_enables_the_entry_animation(self) -> None:
        response = self.client.get(reverse("account_login"), {"intro": "1"})

        self.assertContains(response, "is-auth-animation-pending")
        self.assertContains(response, 'name="login"')
        self.assertContains(response, 'name="password"')
        self.assertContains(response, reverse("guides-public:login"))
        self.assertContains(response, reverse("accounts:access-request"))

    def test_passkey_login_button_is_wired_to_webauthn_form(self) -> None:
        response = self.client.get(reverse("account_login"))

        self.assertContains(response, 'id="passkey_login"')
        self.assertContains(response, 'form="mfa_login"')
        self.assertContains(response, 'id="mfa_login"')
        self.assertContains(response, 'id="mfa_credential"')
        self.assertContains(response, '"login": "passkey_login"')
        self.assertContains(response, '"credential": "mfa_credential"')
        self.assertNotContains(response, 'id="passkey-login"')

    def test_mfa_authentication_matches_the_login_interface(self) -> None:
        organization = Organization.objects.create(name="Laboratoire Alpha")
        user, _membership = self._ready_user(
            "researcher@example.test",
            organization,
            Membership.Role.READER,
        )

        login = self.client.post(
            reverse("account_login"),
            {"login": user.email, "password": "long-test-password-2026"},
        )

        self.assertRedirects(
            login,
            reverse("mfa_authenticate"),
            fetch_redirect_response=False,
        )
        response = self.client.get(reverse("mfa_authenticate"))
        self.assertContains(response, "Vérification en deux étapes")
        self.assertContains(response, "ALLELEFOUNDER")
        self.assertContains(response, 'id="mfa-code"')
        self.assertContains(response, 'name="code"')
        self.assertContains(response, "Vérifier et continuer")
        self.assertContains(response, "Utiliser une clé secrète")
        self.assertContains(response, "Ouvrir le guide d’utilisation")
        self.assertNotContains(response, "is-auth-animation-pending")

    def test_public_access_request_sends_receipt_without_creating_user(self) -> None:
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                reverse("accounts:access-request"),
                {
                    "email": "requester@example.test",
                    "institution": "Laboratoire Alpha",
                    "justification": (
                        "Tester le parcours avec des données synthétiques."
                    ),
                },
            )

        self.assertRedirects(response, reverse("accounts:access-requested"))
        self.assertTrue(
            AccessRequest.objects.filter(email="requester@example.test").exists()
        )
        self.assertFalse(User.objects.filter(email="requester@example.test").exists())
        self.assertEqual(len(mail.outbox), 1)

    def test_staff_can_approve_request_and_send_activation_link(self) -> None:
        staff = User.objects.create_user(
            "staff@example.test", "long-test-password-2026", is_staff=True
        )
        EmailAddress.objects.create(
            user=staff,
            email=staff.email,
            verified=True,
            primary=True,
        )
        Authenticator.objects.create(
            user=staff,
            type=Authenticator.Type.TOTP,
            data={"secret": "synthetic-encrypted-secret"},
        )
        access_request = AccessRequest.objects.create(
            email="requester@example.test",
            institution="Laboratoire Alpha",
            justification="Tester le parcours.",
        )
        self.client.force_login(staff)
        prefix = str(access_request.public_id)

        with (
            patch(
                "allauth.account.internal.flows.reauthentication."
                "is_reauthentication_required",
                return_value=False,
            ),
            self.captureOnCommitCallbacks(execute=True),
        ):
            response = self.client.post(
                reverse(
                    "accounts:approve-access-request",
                    kwargs={"public_id": access_request.public_id},
                ),
                {
                    f"{prefix}-organization": "",
                    f"{prefix}-organization_name": "Laboratoire Alpha",
                    f"{prefix}-role": Membership.Role.ANALYST,
                },
            )

        self.assertRedirects(response, reverse("accounts:access-request-list"))
        access_request.refresh_from_db()
        self.assertEqual(access_request.status, AccessRequest.Status.APPROVED)
        self.assertIsNotNone(access_request.invitation)
        self.assertIn("/invitations/", mail.outbox[-1].body)

    def test_invited_user_can_choose_passkey_during_registration(self) -> None:
        organization = Organization.objects.create(name="Laboratoire Alpha")
        admin = User.objects.create_user(
            "admin@example.test", "long-test-password-2026"
        )
        issued = issue_invitation(
            organization=organization,
            email="passkey@example.test",
            role=Membership.Role.READER,
            invited_by=admin,
            acceptance_url="https://example.test/invitations/{token}/",
        )

        response = self.client.post(
            reverse("accounts:invitation-accept", kwargs={"token": issued.token}),
            {
                "first_name": "Alex",
                "last_name": "Martin",
                "authentication_method": (
                    InvitationAcceptanceForm.AuthenticationMethod.PASSKEY
                ),
                "password1": "",
                "password2": "",
            },
        )

        self.assertRedirects(response, reverse("mfa_add_webauthn"))
        user = User.objects.get(email="passkey@example.test")
        self.assertFalse(user.has_usable_password())
        self.assertTrue(
            EmailAddress.objects.filter(user=user, verified=True, primary=True).exists()
        )
        self.assertEqual(
            self.client.session.get("_auth_user_id"),
            str(user.pk),
        )
        passkey_page = self.client.get(reverse("mfa_add_webauthn"))
        self.assertEqual(passkey_page.status_code, 200)

    def test_invitation_page_renders_fields_organization_and_role(self) -> None:
        organization = Organization.objects.create(name="Laboratoire Alpha")
        admin = User.objects.create_user(
            "admin@example.test", "long-test-password-2026"
        )
        issued = issue_invitation(
            organization=organization,
            email="invitee@example.test",
            role=Membership.Role.READER,
            invited_by=admin,
            acceptance_url="https://example.test/invitations/{token}/",
        )

        response = self.client.get(
            reverse("accounts:invitation-accept", kwargs={"token": issued.token})
        )

        self.assertContains(response, organization.name)
        self.assertContains(response, "Lecteur")
        self.assertContains(response, 'name="first_name"')
        self.assertContains(response, 'name="last_name"')
        self.assertContains(response, 'name="authentication_method"', count=2)
        self.assertContains(response, reverse("guides-public:activate-account"))
        self.assertNotContains(response, "{{ field }}")

    def test_authenticated_user_cannot_create_another_invited_account(self) -> None:
        organization = Organization.objects.create(name="Laboratoire Alpha")
        admin = User.objects.create_user(
            "admin@example.test", "long-test-password-2026"
        )
        issued = issue_invitation(
            organization=organization,
            email="invitee@example.test",
            role=Membership.Role.READER,
            invited_by=admin,
            acceptance_url="https://example.test/invitations/{token}/",
        )
        self.client.force_login(admin)

        response = self.client.post(
            reverse("accounts:invitation-accept", kwargs={"token": issued.token}),
            {
                "first_name": "Alex",
                "last_name": "Martin",
                "authentication_method": (
                    InvitationAcceptanceForm.AuthenticationMethod.PASSKEY
                ),
                "password1": "",
                "password2": "",
            },
        )

        self.assertEqual(response.status_code, 403)
        self.assertFalse(User.objects.filter(email="invitee@example.test").exists())

    def test_dashboard_redirects_anonymous_user_to_login(self) -> None:
        response = self.client.get(reverse("accounts:dashboard"))

        self.assertRedirects(
            response,
            f"{reverse('account_login')}?next={reverse('accounts:dashboard')}",
        )

    def test_dashboard_requires_mfa(self) -> None:
        organization = Organization.objects.create(name="Laboratoire Alpha")
        user = User.objects.create_user("user@example.test", "test-password")
        EmailAddress.objects.create(
            user=user, email=user.email, verified=True, primary=True
        )
        Membership.objects.create(
            user=user, organization=organization, role=Membership.Role.READER
        )
        self.client.force_login(user)

        response = self.client.get(reverse("accounts:dashboard"))

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("mfa_activate_totp"))

    def test_dashboard_presents_the_operational_summary(self) -> None:
        organization = Organization.objects.create(name="Laboratoire Alpha")
        user, _membership = self._ready_user(
            "researcher@example.test",
            organization,
            Membership.Role.ANALYST,
        )
        user.first_name = "Camille"
        user.save(update_fields=("first_name",))
        Study.objects.create(
            organization=organization,
            code="SYNTH-01",
            name="Étude synthétique",
            assembly=Study.Assembly.GRCH38,
            created_by=user,
        )
        self.client.force_login(user)

        response = self.client.get(reverse("accounts:dashboard"))

        self.assertContains(response, "allelefounder-mark.svg")
        self.assertContains(response, "allelefounder-logo-inverse.svg")
        self.assertContains(response, "Bonjour Camille")
        self.assertContains(response, "ALLELEFOUNDER")
        self.assertContains(response, reverse("accounts:profile"))
        self.assertContains(response, "Changer d’utilisateur")
        self.assertNotContains(response, reverse("accounts:team"))
        self.assertContains(response, "nav-icon-overview")
        self.assertContains(response, "nav-icon-studies")
        self.assertContains(response, "nav-icon-analyses")
        self.assertContains(response, "nav-icon-decisions")
        self.assertContains(response, "nav-icon-help")
        self.assertContains(response, 'class="app-workspace"')
        self.assertNotContains(response, 'class="app-header"')
        self.assertContains(response, "Avancement opérationnel")
        self.assertContains(response, "Études à poursuivre")
        self.assertContains(response, "Dernières analyses")
        self.assertContains(response, "+ Nouvelle étude")
        self.assertContains(response, "Étude suivie")
        self.assertContains(response, "Prêtes à vérifier")
        self.assertContains(response, "Avec instantané approuvé")
        self.assertContains(response, "1 sur 8")
        self.assertContains(response, "Étape à poursuivre : Cible")
        self.assertContains(
            response,
            reverse("studies:target", args=(organization.studies.get().public_id,)),
        )
        self.assertContains(response, 'aria-current="page"')
        self.assertContains(response, ">Décisions</span>")
        self.assertNotContains(response, "en brouillon")
        self.assertNotContains(response, "Décisions — lot 8")

    def test_platform_dashboard_keeps_superuser_outside_organizations(self) -> None:
        superuser = User.objects.create_superuser(
            "platform@example.test", "long-test-password-2026"
        )
        EmailAddress.objects.create(
            user=superuser,
            email=superuser.email,
            verified=True,
            primary=True,
        )
        Authenticator.objects.create(
            user=superuser,
            type=Authenticator.Type.TOTP,
            data={"secret": "synthetic-encrypted-secret"},
        )
        self.client.force_login(superuser)

        response = self.client.get(reverse("accounts:platform-dashboard"))

        self.assertContains(response, "Administration de la plateforme")
        self.assertContains(response, "Administration")
        self.assertContains(response, "Changer de compte")
        self.assertContains(
            response,
            f'action="{reverse("account_logout")}"',
        )
        self.assertFalse(Membership.objects.filter(user=superuser).exists())

    def test_platform_admin_can_switch_to_another_account(self) -> None:
        superuser = User.objects.create_superuser(
            "platform@example.test", "long-test-password-2026"
        )
        self.client.force_login(superuser)

        response = self.client.post(reverse("account_logout"))

        self.assertRedirects(response, reverse("home"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_superuser_app_redirects_to_platform_dashboard(self) -> None:
        superuser = User.objects.create_superuser(
            "platform@example.test", "long-test-password-2026"
        )
        self.client.force_login(superuser)

        response = self.client.get(reverse("accounts:dashboard"))

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("accounts:platform-dashboard"))

    def test_platform_dashboard_rejects_organization_user(self) -> None:
        organization = Organization.objects.create(name="Laboratoire Alpha")
        user, _ = self._ready_user(
            "reader@example.test", organization, Membership.Role.READER
        )
        self.client.force_login(user)

        response = self.client.get(reverse("accounts:platform-dashboard"))

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("permission-denied"))

    def test_platform_dashboard_requires_mfa(self) -> None:
        superuser = User.objects.create_superuser(
            "platform@example.test", "long-test-password-2026"
        )
        EmailAddress.objects.create(
            user=superuser,
            email=superuser.email,
            verified=True,
            primary=True,
        )
        self.client.force_login(superuser)

        response = self.client.get(reverse("accounts:platform-dashboard"))

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("mfa_activate_totp"))

    def test_platform_admin_login_redirects_to_global_administration(self) -> None:
        superuser = User.objects.create_superuser(
            "platform@example.test", "long-test-password-2026"
        )
        request = RequestFactory().get(reverse("account_login"))
        request.user = superuser

        redirect_url = PrivateAccountAdapter().get_login_redirect_url(request)

        self.assertEqual(redirect_url, reverse("accounts:platform-dashboard"))

    @override_settings(DEVELOPER_PREVIEW_ENABLED=True)
    def test_superuser_can_preview_an_organization_without_membership(self) -> None:
        organization = Organization.objects.create(name="Laboratoire Alpha")
        superuser = User.objects.create_superuser(
            "platform@example.test", "long-test-password-2026"
        )
        EmailAddress.objects.create(
            user=superuser,
            email=superuser.email,
            verified=True,
            primary=True,
        )
        Authenticator.objects.create(
            user=superuser,
            type=Authenticator.Type.TOTP,
            data={"secret": "synthetic-encrypted-secret"},
        )
        self.client.force_login(superuser)

        response = self.client.post(
            reverse("accounts:start-developer-preview"),
            {
                "organization": organization.pk,
                "role": Membership.Role.ADMIN,
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("accounts:dashboard"))
        self.assertFalse(Membership.objects.filter(user=superuser).exists())
        preview = self.client.session[DEVELOPER_PREVIEW_SESSION_KEY]
        self.assertEqual(preview["organization"], str(organization.public_id))
        self.assertEqual(preview["role"], Membership.Role.ADMIN)

        dashboard = self.client.get(reverse("accounts:dashboard"))
        self.assertContains(dashboard, "Mode développeur")
        self.assertContains(dashboard, organization.name)
        self.assertContains(dashboard, "Administrateur")

    @override_settings(DEVELOPER_PREVIEW_ENABLED=True)
    def test_developer_preview_blocks_business_writes(self) -> None:
        organization = Organization.objects.create(name="Laboratoire Alpha")
        superuser = User.objects.create_superuser(
            "platform@example.test", "long-test-password-2026"
        )
        self.client.force_login(superuser)
        session = self.client.session
        session[DEVELOPER_PREVIEW_SESSION_KEY] = {
            "organization": str(organization.public_id),
            "role": Membership.Role.ADMIN,
        }
        session.save()

        response = self.client.post(
            reverse("accounts:invite-member"),
            {"email": "invitee@example.test", "role": Membership.Role.READER},
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("permission-denied"))
        self.assertFalse(Invitation.objects.exists())

    @override_settings(DEVELOPER_PREVIEW_ENABLED=True)
    def test_superuser_can_leave_developer_preview(self) -> None:
        organization = Organization.objects.create(name="Laboratoire Alpha")
        superuser = User.objects.create_superuser(
            "platform@example.test", "long-test-password-2026"
        )
        EmailAddress.objects.create(
            user=superuser,
            email=superuser.email,
            verified=True,
            primary=True,
        )
        Authenticator.objects.create(
            user=superuser,
            type=Authenticator.Type.TOTP,
            data={"secret": "synthetic-encrypted-secret"},
        )
        self.client.force_login(superuser)
        session = self.client.session
        session[DEVELOPER_PREVIEW_SESSION_KEY] = {
            "organization": str(organization.public_id),
            "role": Membership.Role.ADMIN,
        }
        session.save()

        response = self.client.post(reverse("accounts:stop-developer-preview"))

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("accounts:platform-dashboard"))
        self.assertNotIn(DEVELOPER_PREVIEW_SESSION_KEY, self.client.session)

    def test_no_membership_page_identifies_session_and_allows_logout(self) -> None:
        user = User.objects.create_user(
            "without-membership@example.test", "long-test-password-2026"
        )
        self.client.force_login(user)

        response = self.client.get(reverse("accounts:no-membership"))

        self.assertContains(response, user.email, status_code=403)
        self.assertContains(response, "Changer de compte", status_code=403)
        self.assertContains(
            response,
            f'action="{reverse("account_logout")}"',
            status_code=403,
        )

    def test_recovery_codes_page_links_to_application(self) -> None:
        user = User.objects.create_user(
            "recovery@example.test", "long-test-password-2026"
        )
        recovery_codes = Mock()
        recovery_codes.get_unused_codes.return_value = ["synthetic-code"]
        self.client.force_login(user)

        with patch(
            "allauth.mfa.recovery_codes.views.flows.view_recovery_codes",
            return_value=(recovery_codes, True),
        ):
            response = self.client.get(reverse("mfa_view_recovery_codes"))

        self.assertContains(response, "Accéder à mon espace")
        self.assertContains(response, f'action="{reverse("accounts:dashboard")}"')
        self.assertContains(response, 'name="codes_saved"')
        self.assertContains(response, "required")
        self.assertContains(response, reverse("guides-public:recover-access"))

    def test_team_information_in_profile_is_isolated_to_active_organization(
        self,
    ) -> None:
        alpha = Organization.objects.create(name="Laboratoire Alpha")
        beta = Organization.objects.create(name="Laboratoire Bêta")
        user, _ = self._ready_user("reader@example.test", alpha, Membership.Role.READER)
        Membership.objects.create(
            user=user, organization=beta, role=Membership.Role.READER
        )
        beta_member, _ = self._ready_user(
            "beta@example.test", beta, Membership.Role.ANALYST
        )
        alpha_member, _ = self._ready_user(
            "alpha@example.test", alpha, Membership.Role.ANALYST
        )
        self.client.force_login(user)
        session = self.client.session
        session["active_organization"] = str(beta.public_id)
        session.save()

        response = self.client.get(reverse("accounts:profile"))

        self.assertContains(response, "Équipe")
        self.assertContains(response, beta_member.email)
        self.assertNotContains(response, alpha_member.email)

    def test_legacy_team_page_redirects_to_profile(self) -> None:
        organization = Organization.objects.create(name="Laboratoire Alpha")
        user, _ = self._ready_user(
            "reader@example.test", organization, Membership.Role.READER
        )
        self.client.force_login(user)

        response = self.client.get(reverse("accounts:team"))

        self.assertRedirects(response, reverse("accounts:profile"))

    def test_foreign_organization_selection_returns_not_found(self) -> None:
        alpha = Organization.objects.create(name="Laboratoire Alpha")
        beta = Organization.objects.create(name="Laboratoire Bêta")
        user, _ = self._ready_user("reader@example.test", alpha, Membership.Role.READER)
        self.client.force_login(user)

        response = self.client.post(
            reverse("accounts:organization-select"),
            {"organization": str(beta.public_id)},
        )

        self.assertEqual(response.status_code, 404)

    def test_only_administrator_can_open_invitation_page(self) -> None:
        organization = Organization.objects.create(name="Laboratoire Alpha")
        for role in Membership.Role.values:
            with self.subTest(role=role):
                user, _ = self._ready_user(
                    f"{role.lower()}@example.test", organization, role
                )
                self.client.force_login(user)
                session = self.client.session
                session["active_organization"] = str(organization.public_id)
                session.save()

                response = self.client.get(
                    reverse("accounts:invite-member"), follow=True
                )

                expected_status = 200 if role == Membership.Role.ADMIN else 403
                self.assertEqual(response.status_code, expected_status)
                self.client.logout()

    def test_administrator_can_send_invitation(self) -> None:
        organization = Organization.objects.create(name="Laboratoire Alpha")
        admin, _ = self._ready_user(
            "admin@example.test", organization, Membership.Role.ADMIN
        )
        self.client.force_login(admin)
        session = self.client.session
        session["active_organization"] = str(organization.public_id)
        session.save()

        with (
            patch(
                "allauth.account.internal.flows.reauthentication."
                "is_reauthentication_required",
                return_value=False,
            ),
            self.captureOnCommitCallbacks(execute=True),
        ):
            response = self.client.post(
                reverse("accounts:invite-member"),
                {"email": "invitee@example.test", "role": Membership.Role.ANALYST},
            )

        self.assertRedirects(response, reverse("accounts:profile"))

    def test_administrator_can_change_role_in_active_organization(self) -> None:
        organization = Organization.objects.create(name="Laboratoire Alpha")
        admin, _ = self._ready_user(
            "admin@example.test", organization, Membership.Role.ADMIN
        )
        member, membership = self._ready_user(
            "member@example.test", organization, Membership.Role.READER
        )
        self.client.force_login(admin)
        session = self.client.session
        session["active_organization"] = str(organization.public_id)
        session.save()

        with patch(
            "allauth.account.internal.flows.reauthentication."
            "is_reauthentication_required",
            return_value=False,
        ):
            response = self.client.post(
                reverse(
                    "accounts:change-member-role",
                    kwargs={"public_id": membership.public_id},
                ),
                {"role": Membership.Role.REVIEWER},
            )

        self.assertRedirects(response, reverse("accounts:profile"))
        membership.refresh_from_db()
        self.assertEqual(membership.role, Membership.Role.REVIEWER)
        self.assertEqual(member.email, "member@example.test")

    def test_role_change_cannot_target_another_organization(self) -> None:
        alpha = Organization.objects.create(name="Laboratoire Alpha")
        beta = Organization.objects.create(name="Laboratoire Bêta")
        admin, _ = self._ready_user("admin@example.test", alpha, Membership.Role.ADMIN)
        _, foreign_membership = self._ready_user(
            "foreign@example.test", beta, Membership.Role.READER
        )
        self.client.force_login(admin)
        session = self.client.session
        session["active_organization"] = str(alpha.public_id)
        session.save()

        with patch(
            "allauth.account.internal.flows.reauthentication."
            "is_reauthentication_required",
            return_value=False,
        ):
            response = self.client.post(
                reverse(
                    "accounts:change-member-role",
                    kwargs={"public_id": foreign_membership.public_id},
                ),
                {"role": Membership.Role.ANALYST},
            )

        self.assertEqual(response.status_code, 404)

    def test_role_change_requires_recent_reauthentication(self) -> None:
        organization = Organization.objects.create(name="Laboratoire Alpha")
        admin, _ = self._ready_user(
            "admin@example.test", organization, Membership.Role.ADMIN
        )
        _, membership = self._ready_user(
            "member@example.test", organization, Membership.Role.READER
        )
        self.client.force_login(admin)
        session = self.client.session
        session["active_organization"] = str(organization.public_id)
        session.save()

        response = self.client.post(
            reverse(
                "accounts:change-member-role",
                kwargs={"public_id": membership.public_id},
            ),
            {"role": Membership.Role.REVIEWER},
        )

        expected_path = reverse("account_reauthenticate")
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.url.startswith(expected_path))
        membership.refresh_from_db()
        self.assertEqual(membership.role, Membership.Role.READER)

    def test_existing_account_must_log_in_before_accepting_invitation(self) -> None:
        organization = Organization.objects.create(name="Laboratoire Alpha")
        admin, _ = self._ready_user(
            "admin@example.test", organization, Membership.Role.ADMIN
        )
        existing_user = User.objects.create_user(
            "existing@example.test", "long-test-password-2026"
        )
        issued = issue_invitation(
            organization=organization,
            email=existing_user.email,
            role=Membership.Role.READER,
            invited_by=admin,
            acceptance_url="https://example.test/invitations/{token}/",
        )

        response = self.client.get(
            reverse("accounts:invitation-accept", kwargs={"token": issued.token})
        )

        expected_login = reverse("account_login")
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.url.startswith(expected_login))

    def test_disabled_account_cannot_log_in(self) -> None:
        user = User.objects.create_user(
            "disabled@example.test", "long-test-password-2026"
        )
        user.is_active = False
        user.save(update_fields=("is_active",))

        response = self.client.post(
            reverse("account_login"),
            {
                "login": user.email,
                "password": "long-test-password-2026",
            },
        )

        self.assertRedirects(response, reverse("account_inactive"))
        self.assertNotIn("_auth_user_id", self.client.session)
