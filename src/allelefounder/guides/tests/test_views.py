"""Tests d’accès au Centre d’aide intégré."""

from allauth.account.models import EmailAddress
from allauth.mfa.models import Authenticator
from django.contrib.staticfiles import finders
from django.test import TestCase
from django.urls import reverse

from allelefounder.accounts.models import Membership, Organization, User


class GuideViewTests(TestCase):
    def _activate_ready_member(self) -> Organization:
        organization = Organization.objects.create(name="Laboratoire Alpha")
        user = User.objects.create_user(
            "reader@example.test", "long-test-password-2026"
        )
        EmailAddress.objects.create(
            user=user, email=user.email, verified=True, primary=True
        )
        Authenticator.objects.create(
            user=user,
            type=Authenticator.Type.TOTP,
            data={"secret": "synthetic-encrypted-secret"},
        )
        Membership.objects.create(
            user=user,
            organization=organization,
            role=Membership.Role.READER,
        )
        self.client.force_login(user)
        session = self.client.session
        session["active_organization"] = str(organization.public_id)
        session.save()
        return organization

    def test_public_help_is_available_without_account(self) -> None:
        response = self.client.get(reverse("guides-public:index"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Centre d’aide")
        self.assertContains(response, "Demander et activer un accès")
        self.assertContains(response, reverse("guides-public:request-access"))
        self.assertContains(response, reverse("guides-public:activate-account"))

    def test_public_account_guides_are_complete_and_linked(self) -> None:
        guides = (
            ("guides-public:request-access", "Aucun compte n’est créé"),
            ("guides-public:activate-account", "Il expire sept jours"),
            ("guides-public:login", "Un même téléphone peut contenir"),
            ("guides-public:recover-access", "réinitialisation autonome complète"),
        )

        for route_name, expected_text in guides:
            with self.subTest(route_name=route_name):
                response = self.client.get(reverse(route_name))
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, expected_text)
                self.assertContains(response, reverse("guides-public:index"))

    def test_access_and_login_screens_link_to_contextual_help(self) -> None:
        request_page = self.client.get(reverse("accounts:access-request"))
        login_page = self.client.get(reverse("account_login"))

        self.assertContains(request_page, reverse("guides-public:request-access"))
        self.assertContains(login_page, reverse("guides-public:login"))
        self.assertContains(login_page, reverse("guides-public:recover-access"))
        self.assertContains(login_page, reverse("account_reset_password"))

    def test_app_help_requires_authentication(self) -> None:
        response = self.client.get(reverse("guides-app:index"))

        self.assertRedirects(
            response,
            f"{reverse('account_login')}?next={reverse('guides-app:index')}",
        )

    def test_ready_member_can_open_app_help(self) -> None:
        organization = self._activate_ready_member()

        response = self.client.get(reverse("guides-app:index"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, organization.name)
        self.assertContains(response, "Utiliser AlleleFounder")

    def test_ready_member_can_open_review_and_freeze_guides(self) -> None:
        self._activate_ready_member()

        review = self.client.get(reverse("guides-app:review"))
        freeze = self.client.get(reverse("guides-app:freeze"))

        self.assertContains(review, "Vérifier les entrées avant le gel")
        self.assertContains(freeze, "Geler et approuver les entrées")
        self.assertContains(freeze, "L’approbation est définitive")

    def test_ready_member_can_open_each_study_guide(self) -> None:
        self._activate_ready_member()
        guides = (
            ("guides-app:study-context", "Code projet", "study-context.png"),
            (
                "guides-app:target-variant",
                "Allèles REF et ALT",
                "target-variant.png",
            ),
            (
                "guides-app:families",
                "Le statut clinique n’est jamais",
                "families.png",
            ),
            (
                "guides-app:sources",
                "Seule une confirmation humaine",
                "sources.png",
            ),
            (
                "guides-app:genotypes",
                "Une preuve explicite n’est pas",
                "genotypes.png",
            ),
        )

        for route_name, expected_text, screenshot_name in guides:
            with self.subTest(route_name=route_name):
                response = self.client.get(reverse(route_name))
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, expected_text)
                self.assertContains(response, screenshot_name)
                self.assertContains(response, "Exemple synthétique")
                self.assertContains(response, "alt=")
                self.assertContains(response, 'class="guide-content settings-card')

    def test_contextual_guide_only_presents_the_requested_step(self) -> None:
        self._activate_ready_member()

        response = self.client.get(reverse("guides-app:study-context"))

        self.assertContains(response, "Définir le contexte de l’étude")
        self.assertNotContains(response, "Variante cible")
        self.assertNotContains(response, reverse("guides-app:target-variant"))

    def test_study_guide_screenshots_are_packaged_as_static_assets(self) -> None:
        screenshot_names = (
            "study-context.png",
            "target-variant.png",
            "families.png",
            "individual-create.png",
            "sources.png",
            "genotypes.png",
        )

        for screenshot_name in screenshot_names:
            with self.subTest(screenshot_name=screenshot_name):
                path = f"allelefounder/images/guides/{screenshot_name}"
                self.assertIsNotNone(finders.find(path))

    def test_family_guide_explains_individual_creation_with_a_screenshot(self) -> None:
        self._activate_ready_member()

        response = self.client.get(reverse("guides-app:families"))

        self.assertContains(response, "individual-create.png")
        self.assertContains(response, "création d’un individu en taille réelle")
        self.assertContains(response, "Aucun génotype n’est saisi")

    def test_group_guide_separates_local_controls_from_external_panels(self) -> None:
        self._activate_ready_member()

        response = self.client.get(reverse("guides-app:groups"))

        self.assertContains(response, "Définir les groupes analytiques")
        self.assertContains(response, "Un panel externe n’est pas un groupe local")
        self.assertContains(response, "colonnes cliniques et de génotype sont refusées")

    def test_analysis_catalog_guide_explains_bounded_parameters(self) -> None:
        self._activate_ready_member()

        response = self.client.get(reverse("guides-app:analysis-catalog"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Comprendre le catalogue d’analyse")
        self.assertContains(response, "liste blanche du profil")
        self.assertContains(response, reverse("analyses:catalog"))

    def test_contextual_guide_returns_to_its_study_step(self) -> None:
        self._activate_ready_member()
        step_url = "/app/studies/synthetic-study/context/"

        response = self.client.get(
            reverse("guides-app:study-context"), {"next": step_url}
        )

        self.assertContains(response, f'href="{step_url}"')
        self.assertContains(response, "Revenir à l’étape")

    def test_contextual_guide_rejects_an_external_return_url(self) -> None:
        self._activate_ready_member()

        response = self.client.get(
            reverse("guides-app:study-context"),
            {"next": "https://example.test/collect"},
        )

        self.assertNotContains(response, "https://example.test/collect")
        self.assertContains(response, reverse("studies:list"))
        self.assertContains(response, "Revenir aux études")
