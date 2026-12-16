"""Tests des rôles et de l'isolation HTTP des études."""

import hashlib
import tempfile
from pathlib import Path
from unittest.mock import patch

from allauth.account.models import EmailAddress
from allauth.mfa.models import Authenticator
from django.contrib.staticfiles import finders
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from allelefounder.accounts.access import DEVELOPER_PREVIEW_SESSION_KEY
from allelefounder.accounts.models import (
    Membership,
    Organization,
    PersonalOpenAICredential,
    User,
)
from allelefounder.studies.models import (
    AnalyticalGroup,
    BiologicalSample,
    ClinicalResearchTask,
    ClinicalRevisionProposal,
    Family,
    Individual,
    Study,
    StudyAnalysisPreparation,
    StudyBibliographyReference,
    StudyClinicalContext,
    TargetVariant,
)


class StudyViewTests(TestCase):
    def test_clinical_assistant_monitor_respects_hidden_state(self) -> None:
        resolved_path = finders.find("allelefounder/css/study-preparation.css")
        self.assertIsNotNone(resolved_path)
        stylesheet = Path(str(resolved_path)).read_text(encoding="utf-8")
        hidden_rule = stylesheet.split(
            ".clinical-assistant-monitor[hidden] {",
            maxsplit=1,
        )[1].split("}", maxsplit=1)[0]

        self.assertIn("display: none;", hidden_rule)

    def test_clinical_assistant_session_grows_with_its_thread(self) -> None:
        resolved_path = finders.find("allelefounder/css/study-preparation.css")
        self.assertIsNotNone(resolved_path)
        stylesheet = Path(str(resolved_path)).read_text(encoding="utf-8")
        session_rule = stylesheet.split(
            ".clinical-revision-session {",
            maxsplit=1,
        )[1].split("}", maxsplit=1)[0]

        self.assertIn("height: max-content;", session_rule)
        self.assertIn("min-height: 100%;", session_rule)

        answer_rule = stylesheet.split(
            ".clinical-assistant-answer {",
            maxsplit=1,
        )[1].split("}", maxsplit=1)[0]
        self.assertIn("font-size: var(--text-sm);", answer_rule)

    def test_clinical_revision_trigger_uses_compact_action_size(self) -> None:
        resolved_path = finders.find("allelefounder/css/study-preparation.css")
        self.assertIsNotNone(resolved_path)
        stylesheet = Path(str(resolved_path)).read_text(encoding="utf-8")
        trigger_rule = stylesheet.split(
            ".clinical-revision-trigger {",
            maxsplit=1,
        )[1].split("}", maxsplit=1)[0]

        self.assertIn("min-height: var(--target-compact);", trigger_rule)
        self.assertIn("padding: 0 var(--space-2);", trigger_rule)
        self.assertIn("font-size: var(--text-xs);", trigger_rule)

    def test_clinical_report_description_is_justified(self) -> None:
        resolved_path = finders.find("allelefounder/css/study-preparation.css")
        self.assertIsNotNone(resolved_path)
        stylesheet = Path(str(resolved_path)).read_text(encoding="utf-8")
        description_rule = stylesheet.split(
            ".clinical-report-description {",
            maxsplit=1,
        )[1].split("}", maxsplit=1)[0]

        self.assertIn("text-align: justify;", description_rule)
        self.assertIn("hyphens: auto;", description_rule)

    def test_disabled_decisions_aligns_with_navigation_links(self) -> None:
        resolved_path = finders.find("allelefounder/css/base.css")
        self.assertIsNotNone(resolved_path)
        stylesheet = Path(str(resolved_path)).read_text(encoding="utf-8")
        navigation_rule = stylesheet.split(
            ".app-nav-list a,\n.nav-disabled,\n.nav-logout {",
            maxsplit=1,
        )[1].split("}", maxsplit=1)[0]

        self.assertIn("justify-content: flex-start;", navigation_rule)

    def test_study_action_hover_styles_keep_labels_readable(self) -> None:
        asset_expectations = {
            "allelefounder/css/base.css": (
                ".button:hover,",
                ".button:active,",
                "color: var(--color-surface);",
                "background: var(--color-brand-dark);",
            ),
            "allelefounder/css/study-preparation.css": (
                ".bibliography-filter:hover,",
                ".bibliography-filter:active",
                "color: var(--color-brand-deep);",
                "background: var(--color-brand-soft);",
            ),
            "allelefounder/css/study-workflow.css": (
                ".study-workflow-link:hover",
                "color: var(--color-brand-dark);",
                "background: var(--color-canvas);",
            ),
        }

        for asset_path, declarations in asset_expectations.items():
            with self.subTest(asset_path=asset_path):
                resolved_path = finders.find(asset_path)
                self.assertIsNotNone(resolved_path)
                stylesheet = Path(str(resolved_path)).read_text(encoding="utf-8")
                for declaration in declarations:
                    self.assertIn(declaration, stylesheet)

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

    def _create_clinical_context_with_references(
        self,
        study: Study,
        *,
        count: int = 18,
    ) -> StudyClinicalContext:
        clinical_context = StudyClinicalContext.objects.create(
            organization=study.organization,
            study=study,
            syndrome_name="Syndrome de démonstration",
            gene_symbol="GENE1",
            phenotype_terms="Phénotype synthétique",
            clinical_description="Description clinique synthétique et sourcée.",
            updated_by=self.analyst,
        )
        checked_at = timezone.now()
        for index in range(1, count + 1):
            StudyBibliographyReference.objects.create(
                organization=study.organization,
                study=study,
                clinical_context=clinical_context,
                provider=StudyBibliographyReference.Provider.NCBI_PMC,
                provider_identifier=f"PMC{index:07d}",
                discovery_sources=[StudyBibliographyReference.Provider.NCBI_PMC],
                title=f"Publication synthétique {index}",
                authors="Martin et al.",
                publication_year=2026,
                pmid=f"{index:08d}",
                pmcid=f"PMC{index:07d}",
                full_text_url=(
                    f"https://pmc.ncbi.nlm.nih.gov/articles/PMC{index:07d}/"
                ),
                verification_status=(
                    StudyBibliographyReference.VerificationStatus.VERIFIED
                ),
                access_status=StudyBibliographyReference.AccessStatus.OPEN,
                publication_status=(
                    StudyBibliographyReference.PublicationStatus.CURRENT
                ),
                claims="Affirmation synthétique associée.",
                is_selected=index <= 2,
                sort_order=index,
                identity_checked_at=checked_at,
                access_checked_at=checked_at,
            )
        return clinical_context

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

    def test_context_saves_analysis_preparation_without_launching_a_run(self) -> None:
        study = Study.objects.create(
            organization=self.organization,
            created_by=self.analyst,
            code="SYNTH-PREP",
            name="Préparation synthétique",
            assembly=Study.Assembly.GRCH38,
        )
        self._activate(self.analyst, self.organization)

        response = self.client.post(
            reverse("studies:context", args=(study.public_id,)),
            {
                "form_kind": "preparation",
                "revision": study.revision,
                "inheritance_mode": (
                    StudyAnalysisPreparation.InheritanceMode.AUTOSOMAL_RECESSIVE
                ),
                "variant_effect": StudyAnalysisPreparation.VariantEffect.RECESSIVE,
                "penetrance": StudyAnalysisPreparation.Penetrance.INCOMPLETE,
                "selected_analyses": ["KING_KINSHIP", "ROH", "FOUNDER_EFFECT"],
            },
        )

        self.assertRedirects(
            response, reverse("studies:context", args=(study.public_id,))
        )
        preparation = StudyAnalysisPreparation.objects.get(study=study)
        self.assertEqual(
            preparation.selected_analyses,
            ["KING_KINSHIP", "ROH", "FOUNDER_EFFECT"],
        )
        self.assertEqual(study.analysis_runs.count(), 0)

    def test_context_disables_only_sections_unused_by_saved_analyses(self) -> None:
        study = Study.objects.create(
            organization=self.organization,
            created_by=self.analyst,
            code="SYNTH-SELECTION",
            name="Sélection synthétique",
            assembly=Study.Assembly.GRCH38,
        )
        StudyAnalysisPreparation.objects.create(
            study=study,
            selected_analyses=["KING_KINSHIP"],
            updated_by=self.analyst,
        )
        self._activate(self.analyst, self.organization)

        response = self.client.get(reverse("studies:context", args=(study.public_id,)))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'data-requirement-level="NOT_REQUIRED"', count=3)
        self.assertContains(response, 'aria-disabled="true"', count=3)
        self.assertContains(response, 'data-requirement-level="OPTIONAL"', count=1)
        self.assertContains(response, 'data-requirement-level="REQUIRED"', count=1)
        self.assertContains(response, 'data-engine-availability="NOT_IMPLEMENTED"')

    def test_context_saves_preparation_before_opening_an_allowed_step(self) -> None:
        study = Study.objects.create(
            organization=self.organization,
            created_by=self.analyst,
            code="SYNTH-NAVIGATION",
            name="Navigation synthétique",
            assembly=Study.Assembly.GRCH38,
        )
        self._activate(self.analyst, self.organization)

        response = self.client.post(
            reverse("studies:context", args=(study.public_id,)),
            {
                "form_kind": "preparation",
                "preparation_next_route": "studies:families",
                "revision": study.revision,
                "inheritance_mode": StudyAnalysisPreparation.InheritanceMode.UNKNOWN,
                "variant_effect": StudyAnalysisPreparation.VariantEffect.ADDITIVE,
                "penetrance": StudyAnalysisPreparation.Penetrance.UNKNOWN,
                "selected_analyses": ["KING_KINSHIP"],
            },
        )

        self.assertRedirects(
            response,
            reverse("studies:families", args=(study.public_id,)),
        )
        preparation = StudyAnalysisPreparation.objects.get(study=study)
        self.assertEqual(preparation.selected_analyses, ["KING_KINSHIP"])

        families = self.client.get(reverse("studies:families", args=(study.public_id,)))
        self.assertContains(
            families,
            'data-requirement-level="NOT_REQUIRED"',
            count=3,
        )
        self.assertContains(families, 'aria-disabled="true"', count=3)
        self.assertContains(
            families,
            'data-requirement-level="OPTIONAL"',
            count=1,
        )

    def test_context_rejects_unknown_preparation_navigation_route(self) -> None:
        study = Study.objects.create(
            organization=self.organization,
            created_by=self.analyst,
            code="SYNTH-NAVIGATION-SAFE",
            name="Navigation sûre synthétique",
            assembly=Study.Assembly.GRCH38,
        )
        self._activate(self.analyst, self.organization)

        response = self.client.post(
            reverse("studies:context", args=(study.public_id,)),
            {
                "form_kind": "preparation",
                "preparation_next_route": "https://example.test/escape",
                "revision": study.revision,
                "inheritance_mode": StudyAnalysisPreparation.InheritanceMode.UNKNOWN,
                "variant_effect": StudyAnalysisPreparation.VariantEffect.ADDITIVE,
                "penetrance": StudyAnalysisPreparation.Penetrance.UNKNOWN,
                "selected_analyses": ["KING_KINSHIP"],
            },
        )

        self.assertRedirects(
            response,
            reverse("studies:context", args=(study.public_id,)),
        )

    def test_context_places_scrollable_bibliography_before_transmission(self) -> None:
        study = Study.objects.create(
            organization=self.organization,
            created_by=self.analyst,
            code="SYNTH-BIBLIO",
            name="Bibliographie synthétique",
            assembly=Study.Assembly.GRCH38,
        )
        self._create_clinical_context_with_references(study)
        self._activate(self.analyst, self.organization)

        response = self.client.get(reverse("studies:context", args=(study.public_id,)))
        content = response.content.decode()

        self.assertContains(response, "5 affichées sur 18 références")
        self.assertContains(response, 'class="bibliography-list"')
        self.assertContains(response, 'class="bibliography-item"', count=18)
        self.assertContains(response, "annexe Bibliographie")
        self.assertContains(response, "PMCID", count=18)
        self.assertContains(response, "Rechercher des références")
        self.assertContains(response, 'class="bibliography-search"')
        self.assertContains(
            response,
            "Avant de générer le résumé, sélectionnez dans la bibliographie",
        )
        self.assertContains(
            response,
            "Longueur attendue pour le rapport : 1 000 à 3 000 mots.",
        )
        self.assertContains(response, 'class="bibliography-report-note"', count=1)
        self.assertNotContains(response, "PubMed Central")
        self.assertNotContains(response, "Identité confirmée")
        self.assertNotContains(response, "Réinitialiser")
        self.assertNotContains(response, "Enregistrer le brouillon")
        self.assertNotContains(
            response,
            "Aucun calcul scientifique n’est lancé à cette étape.",
        )
        self.assertNotContains(
            response,
            "Le texte généré n’est ni un diagnostic ni une conclusion scientifique",
        )
        self.assertContains(response, "bibliography-icon-action", count=36)
        self.assertNotContains(response, "Avant insertion dans le rapport")
        self.assertNotContains(response, 'class="clinical-validation-checklist"')
        self.assertContains(response, 'class="clinical-validation-status"')
        self.assertContains(response, 'data-state="ready"')
        self.assertContains(
            response,
            "Les sources sont sélectionnées et vérifiées. "
            "La description peut être validée.",
        )
        self.assertLess(
            content.index("Contexte clinique et bibliographie"),
            content.index("Modèle de transmission"),
        )
        self.assertLess(
            content.index("Rechercher des références"),
            content.index("Bibliographie vérifiée"),
        )
        self.assertLess(
            content.index("Avant de générer le résumé"),
            content.index("Synthèse clinique et scientifique destinée au rapport"),
        )
        self.assertLess(
            content.index("Synthèse clinique et scientifique destinée au rapport"),
            content.index("Synthèse bibliographique"),
        )
        self.assertNotContains(response, "Description clinique destinée au rapport")
        self.assertLess(
            content.index("Synthèse bibliographique"),
            content.index("Valider la description"),
        )
        self.assertLess(
            content.index("Valider la description"),
            content.index("Enregistrer"),
        )
        self.assertContains(
            response,
            "Donnée clinique indépendante, renseignée à partir de l’observation",
        )

    def test_validated_description_uses_confirmed_button_state(self) -> None:
        study = Study.objects.create(
            organization=self.organization,
            created_by=self.analyst,
            code="SYNTH-VALIDATED-CONTEXT",
            name="Contexte clinique validé",
            assembly=Study.Assembly.GRCH38,
        )
        clinical_context = self._create_clinical_context_with_references(study)
        clinical_context.status = StudyClinicalContext.Status.VALIDATED
        clinical_context.validated_by = self.analyst
        clinical_context.validated_at = timezone.now()
        clinical_context.save(
            update_fields=["status", "validated_by", "validated_at", "updated_at"]
        )
        self._activate(self.analyst, self.organization)

        response = self.client.get(reverse("studies:context", args=(study.public_id,)))
        content = response.content.decode()

        self.assertContains(response, "Description validée")
        self.assertNotContains(response, "Valider la description")
        self.assertIn(
            '<button class="button" type="submit" '
            'name="clinical_action" value="validate">',
            content,
        )

    def test_analyst_can_dismiss_and_restore_a_bibliography_reference(self) -> None:
        study = Study.objects.create(
            organization=self.organization,
            created_by=self.analyst,
            code="SYNTH-BIBLIO-ACTION",
            name="Tri bibliographique synthétique",
            assembly=Study.Assembly.GRCH38,
        )
        self._create_clinical_context_with_references(study, count=1)
        reference = StudyBibliographyReference.objects.get(study=study)
        self._activate(self.analyst, self.organization)

        dismissed = self.client.post(
            reverse(
                "studies:bibliography-reference-dismiss",
                args=(study.public_id, reference.public_id),
            ),
            {"revision": study.revision},
        )

        reference.refresh_from_db()
        study.refresh_from_db()
        self.assertRedirects(
            dismissed,
            (
                reverse("studies:context", args=(study.public_id,))
                + "?bibliography_filter=all#bibliography-title"
            ),
        )
        self.assertTrue(reference.is_dismissed)
        self.assertFalse(reference.is_selected)
        visible_page = self.client.get(
            reverse("studies:context", args=(study.public_id,))
        )
        dismissed_page = self.client.get(
            reverse("studies:context", args=(study.public_id,)),
            {"bibliography_filter": "dismissed"},
        )
        self.assertNotContains(visible_page, reference.title)
        self.assertContains(dismissed_page, reference.title)
        self.assertContains(dismissed_page, "Restaurer")

        restored = self.client.post(
            reverse(
                "studies:bibliography-reference-restore",
                args=(study.public_id, reference.public_id),
            ),
            {"revision": study.revision},
        )

        reference.refresh_from_db()
        self.assertRedirects(
            restored,
            (
                reverse("studies:context", args=(study.public_id,))
                + "?bibliography_filter=dismissed#bibliography-title"
            ),
        )
        self.assertFalse(reference.is_dismissed)

    def test_bibliography_dismissal_is_tenant_scoped(self) -> None:
        study = Study.objects.create(
            organization=self.other_organization,
            created_by=self.analyst,
            code="HIDDEN-BIBLIO",
            name="Bibliographie inaccessible",
            assembly=Study.Assembly.GRCH38,
        )
        self._create_clinical_context_with_references(study, count=1)
        reference = StudyBibliographyReference.objects.get(study=study)
        self._activate(self.analyst, self.organization)

        response = self.client.post(
            reverse(
                "studies:bibliography-reference-dismiss",
                args=(study.public_id, reference.public_id),
            ),
            {"revision": study.revision},
        )

        reference.refresh_from_db()
        self.assertEqual(response.status_code, 404)
        self.assertFalse(reference.is_dismissed)

    @patch("allelefounder.studies.clinical_research.search_bibliography_sources")
    def test_bibliography_search_post_only_queues_work(self, mocked_search) -> None:
        study = Study.objects.create(
            organization=self.organization,
            created_by=self.analyst,
            code="SYNTH-NETWORK",
            name="Recherche non raccordée",
            assembly=Study.Assembly.GRCH38,
        )
        self._activate(self.analyst, self.organization)

        response = self.client.post(
            reverse("studies:context", args=(study.public_id,)),
            {
                "form_kind": "clinical",
                "clinical_action": "search",
                "revision": study.revision,
                "syndrome_name": "Syndrome de démonstration",
                "gene_symbol": "GENE1",
                "phenotype_terms": "",
                "clinical_description": "",
            },
        )

        self.assertRedirects(
            response,
            reverse("studies:context", args=(study.public_id,)),
        )
        self.assertTrue(StudyClinicalContext.objects.filter(study=study).exists())
        self.assertTrue(
            ClinicalResearchTask.objects.filter(
                study=study,
                action=ClinicalResearchTask.Action.SEARCH_SOURCES,
                status=ClinicalResearchTask.Status.READY,
            ).exists()
        )
        mocked_search.assert_not_called()

    @patch("allelefounder.studies.clinical_research.search_bibliography_sources")
    def test_bibliography_search_accepts_a_syndrome_without_gene(
        self,
        mocked_search,
    ) -> None:
        study = Study.objects.create(
            organization=self.organization,
            created_by=self.analyst,
            code="SYNTH-SYNDROME-ONLY",
            name="Recherche par syndrome",
            assembly=Study.Assembly.GRCH38,
        )
        self._activate(self.analyst, self.organization)

        response = self.client.post(
            reverse("studies:context", args=(study.public_id,)),
            {
                "form_kind": "clinical",
                "clinical_action": "search",
                "revision": study.revision,
                "syndrome_name": "Syndrome de démonstration",
                "gene_symbol": "",
                "phenotype_terms": "",
                "clinical_description": "",
            },
        )

        self.assertRedirects(
            response,
            reverse("studies:context", args=(study.public_id,)),
        )
        self.assertEqual(study.clinical_context.gene_symbol, "")
        mocked_search.assert_not_called()

    @patch("allelefounder.studies.clinical_research.search_bibliography_sources")
    def test_bibliography_search_accepts_a_gene_without_syndrome(
        self,
        mocked_search,
    ) -> None:
        study = Study.objects.create(
            organization=self.organization,
            created_by=self.analyst,
            code="SYNTH-GENE-ONLY",
            name="Recherche par gène",
            assembly=Study.Assembly.GRCH38,
        )
        self._activate(self.analyst, self.organization)

        response = self.client.post(
            reverse("studies:context", args=(study.public_id,)),
            {
                "form_kind": "clinical",
                "clinical_action": "search",
                "revision": study.revision,
                "syndrome_name": "",
                "gene_symbol": "dock6",
                "phenotype_terms": "",
                "clinical_description": "",
            },
        )

        self.assertRedirects(
            response,
            reverse("studies:context", args=(study.public_id,)),
        )
        self.assertEqual(study.clinical_context.gene_symbol, "DOCK6")
        mocked_search.assert_not_called()

    def test_bibliography_search_rejects_an_empty_clinical_identity(self) -> None:
        study = Study.objects.create(
            organization=self.organization,
            created_by=self.analyst,
            code="SYNTH-NO-IDENTITY",
            name="Recherche sans critère",
            assembly=Study.Assembly.GRCH38,
        )
        self._activate(self.analyst, self.organization)

        response = self.client.post(
            reverse("studies:context", args=(study.public_id,)),
            {
                "form_kind": "clinical",
                "clinical_action": "search",
                "revision": study.revision,
                "syndrome_name": "",
                "gene_symbol": "",
                "phenotype_terms": "",
                "clinical_description": "",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            "Renseignez au moins un syndrome, une maladie ou un gène étudié.",
        )
        self.assertFalse(StudyClinicalContext.objects.filter(study=study).exists())
        self.assertFalse(ClinicalResearchTask.objects.filter(study=study).exists())

    def test_context_monitors_an_active_clinical_task(self) -> None:
        study = Study.objects.create(
            organization=self.organization,
            created_by=self.analyst,
            code="SYNTH-POLL",
            name="Suivi documentaire synthétique",
            assembly=Study.Assembly.GRCH38,
        )
        clinical_context = self._create_clinical_context_with_references(study, count=1)
        task = ClinicalResearchTask.objects.create(
            organization=self.organization,
            study=study,
            clinical_context=clinical_context,
            requested_by=self.analyst,
            action=ClinicalResearchTask.Action.SEARCH_SOURCES,
            status=ClinicalResearchTask.Status.READY,
            input_sha256="0" * 64,
            available_at=timezone.now(),
        )
        self._activate(self.analyst, self.organization)

        page = self.client.get(reverse("studies:context", args=(study.public_id,)))
        status_url = reverse(
            "studies:clinical-research-task-status",
            args=(study.public_id,),
        )
        pending = self.client.get(status_url)
        task.status = ClinicalResearchTask.Status.SUCCEEDED
        task.finished_at = timezone.now()
        task.save(update_fields=("status", "finished_at", "updated_at"))
        finished = self.client.get(status_url)

        self.assertContains(page, f'data-clinical-task-status-url="{status_url}"')
        self.assertContains(page, "clinical-task-monitor")
        self.assertContains(page, 'value="search" disabled')
        self.assertContains(page, 'value="generate" disabled')
        self.assertEqual(pending.json(), {"has_active_tasks": True})
        self.assertEqual(finished.json(), {"has_active_tasks": False})
        self.assertEqual(pending.headers["Cache-Control"], "no-store")

    def test_clinical_task_status_does_not_reveal_another_organization(self) -> None:
        self._activate(self.analyst, self.organization)

        response = self.client.get(
            reverse(
                "studies:clinical-research-task-status",
                args=(self.other_study.public_id,),
            )
        )

        self.assertEqual(response.status_code, 404)

    def test_clinical_report_preview_ends_with_selected_bibliography(self) -> None:
        study = Study.objects.create(
            organization=self.organization,
            created_by=self.analyst,
            code="SYNTH-REPORT",
            name="Rapport synthétique",
            assembly=Study.Assembly.GRCH38,
        )
        clinical_context = self._create_clinical_context_with_references(
            study,
            count=6,
        )
        clinical_context.synthesis_citation_order = ["PMC0000002", "PMC0000001"]
        clinical_context.save(update_fields=("synthesis_citation_order", "updated_at"))
        self._activate(self.reader, self.organization)

        response = self.client.get(
            reverse("studies:clinical-report-preview", args=(study.public_id,))
        )

        self.assertContains(response, "Synthèse bibliographique")
        self.assertContains(
            response,
            '<h1 class="clinical-report-heading-title">SYNTH-REPORT</h1>',
            html=True,
        )
        self.assertContains(response, 'aria-label="Retour au contexte"')
        self.assertNotContains(response, "Contexte clinique de SYNTH-REPORT")
        self.assertNotContains(
            response,
            "Cette prévisualisation ne publie aucun rapport",
        )
        self.assertContains(response, "Limite du corpus bibliographique")
        self.assertContains(
            response,
            "Cette synthèse repose uniquement sur les articles en accès libre",
        )
        self.assertContains(
            response,
            "Elle ne dispense pas de lire intégralement et d’évaluer",
        )
        self.assertContains(response, "Annexe")
        self.assertContains(response, "Bibliographie")
        self.assertContains(response, "Publication synthétique", count=2)
        self.assertContains(response, "Texte intégral libre")
        content = response.content.decode()
        self.assertLess(
            content.index("Publication synthétique 2"),
            content.index("Publication synthétique 1"),
        )

    def test_clinical_report_preview_exposes_controlled_revision_to_analyst(
        self,
    ) -> None:
        study = Study.objects.create(
            organization=self.organization,
            created_by=self.analyst,
            code="SYNTH-REVISION",
            name="Révision synthétique",
            assembly=Study.Assembly.GRCH38,
        )
        self._create_clinical_context_with_references(study, count=1)
        self._activate(self.analyst, self.organization)

        response = self.client.get(
            reverse("studies:clinical-report-preview", args=(study.public_id,))
        )

        self.assertNotContains(response, "Comprendre ou réviser ce passage")
        self.assertNotContains(
            response,
            "Demandez une explication en langage accessible",
        )
        self.assertContains(response, "Demander à l’IA")
        self.assertContains(response, 'class="clinical-revision-panel')
        self.assertContains(response, 'aria-label="Assistant IA"')
        self.assertContains(response, 'aria-label="Fermer l’assistant"')
        self.assertContains(response, "×")
        self.assertNotContains(response, "<dialog")
        self.assertContains(response, "Configurez et vérifiez votre connexion IA")
        self.assertContains(response, "clinical-report-preview")

        PersonalOpenAICredential.objects.create(
            user=self.analyst,
            encrypted_api_key="synthetic-encrypted-key",
            key_hint="test",
            status=PersonalOpenAICredential.Status.VERIFIED,
        )
        configured_response = self.client.get(
            reverse("studies:clinical-report-preview", args=(study.public_id,))
        )

        self.assertContains(configured_response, 'type="hidden" name="source_excerpt"')
        self.assertContains(configured_response, "\n Expliquer</label>")
        self.assertContains(configured_response, "\n Réviser</label>")
        self.assertContains(configured_response, 'class="clinical-assistance-modes"')
        self.assertContains(
            configured_response,
            'aria-describedby="clinical-assistance-mode-help"',
        )
        self.assertLess(
            configured_response.content.find(b'id="id_instruction"'),
            configured_response.content.find(b'id="id_request_kind"'),
        )
        self.assertContains(configured_response, "Demandes rapides")
        self.assertContains(configured_response, "Langage simple")
        self.assertContains(configured_response, "Demander à l’IA")
        self.assertContains(configured_response, "clinical-revision-panel")

        clinical_context = StudyClinicalContext.objects.get(study=study)
        ClinicalRevisionProposal.objects.create(
            organization=self.organization,
            study=study,
            clinical_context=clinical_context,
            requested_by=self.analyst,
            source_description_sha256="0" * 64,
            source_excerpt="Description clinique synthétique et sourcée.",
            selection_start=0,
            selection_end=44,
            instruction="Raccourcir la phrase.",
            proposed_text="Description clinique synthétique.",
            change_summary="Passage raccourci.",
            status=ClinicalRevisionProposal.Status.READY,
        )
        ready_response = self.client.get(
            reverse("studies:clinical-report-preview", args=(study.public_id,))
        )

        self.assertNotContains(
            ready_response,
            "data-clinical-revision-auto-open",
        )
        self.assertContains(ready_response, 'class="clinical-revision-panel')
        self.assertContains(ready_response, "hidden")
        self.assertContains(ready_response, "Description clinique synthétique.")
        self.assertContains(ready_response, "clinical-revision-decision", count=2)
        self.assertContains(ready_response, 'value="dismiss"')
        self.assertContains(ready_response, 'value="apply"')

        ClinicalRevisionProposal.objects.create(
            organization=self.organization,
            study=study,
            clinical_context=clinical_context,
            requested_by=self.analyst,
            source_description_sha256="0" * 64,
            source_excerpt="épissage",
            selection_start=0,
            selection_end=8,
            request_kind=ClinicalRevisionProposal.RequestKind.EXPLANATION,
            instruction="Expliquer ce terme.",
            explanation_text="Définition synthétique accessible.",
            change_summary="Explication générale.",
            status=ClinicalRevisionProposal.Status.READY,
        )
        explanation_response = self.client.get(
            reverse("studies:clinical-report-preview", args=(study.public_id,))
        )

        self.assertContains(explanation_response, "Définition synthétique accessible")
        self.assertContains(explanation_response, "clinical-assistant-thread")
        self.assertNotContains(explanation_response, "Explication générale.")
        self.assertNotContains(explanation_response, "Fermer l’explication")
        self.assertNotContains(explanation_response, "Poser une autre question")
        self.assertNotContains(
            explanation_response,
            "Cette explication générale est générée par une IA",
        )
        self.assertNotContains(explanation_response, 'value="apply"')

    @patch("allelefounder.studies.views.queue_clinical_revision")
    def test_reader_can_request_explanation_but_cannot_request_revision(
        self,
        queue_revision,
    ) -> None:
        study = Study.objects.create(
            organization=self.organization,
            created_by=self.analyst,
            code="SYNTH-READER-HELP",
            name="Aide synthétique en lecture",
            assembly=Study.Assembly.GRCH38,
        )
        self._create_clinical_context_with_references(study, count=1)
        PersonalOpenAICredential.objects.create(
            user=self.reader,
            encrypted_api_key="synthetic-encrypted-key",
            key_hint="test",
            status=PersonalOpenAICredential.Status.VERIFIED,
        )
        self._activate(self.reader, self.organization)

        preview = self.client.get(
            reverse("studies:clinical-report-preview", args=(study.public_id,))
        )

        self.assertContains(preview, "Demander à l’IA")
        self.assertContains(preview, "Langage simple")
        self.assertContains(preview, "Définir les termes")
        self.assertContains(preview, "\n Expliquer</label>")
        self.assertNotContains(preview, "Simplifier le texte")
        self.assertNotContains(preview, "Corriger la forme")
        self.assertNotContains(preview, "\n Réviser</label>")

        explanation = self.client.post(
            reverse("studies:clinical-revision-request", args=(study.public_id,)),
            {
                "revision": study.revision,
                "source_excerpt": "Description clinique",
                "selection_start": 0,
                "selection_end": 20,
                "request_kind": ClinicalRevisionProposal.RequestKind.EXPLANATION,
                "instruction": "Expliquer simplement.",
            },
        )

        self.assertRedirects(
            explanation,
            reverse("studies:clinical-report-preview", args=(study.public_id,)),
        )
        queue_revision.assert_called_once()
        queue_revision.reset_mock()

        revision = self.client.post(
            reverse("studies:clinical-revision-request", args=(study.public_id,)),
            {
                "revision": study.revision,
                "source_excerpt": "Description clinique",
                "selection_start": 0,
                "selection_end": 20,
                "request_kind": ClinicalRevisionProposal.RequestKind.REVISION,
                "instruction": "Réécrire ce passage.",
            },
            HTTP_ACCEPT="application/json",
        )

        self.assertEqual(revision.status_code, 403)
        self.assertIn("pas de le réviser", revision.json()["message"])
        queue_revision.assert_not_called()

    @patch("allelefounder.studies.views.queue_clinical_revision")
    def test_clinical_revision_accepts_browser_multiline_selection(
        self,
        queue_revision,
    ) -> None:
        study = Study.objects.create(
            organization=self.organization,
            created_by=self.analyst,
            code="SYNTH-MULTILINE",
            name="Révision multiligne synthétique",
            assembly=Study.Assembly.GRCH38,
        )
        self._create_clinical_context_with_references(study, count=1)
        self._activate(self.analyst, self.organization)
        source_excerpt = "Titre synthétique\n\nPhrase clinique synthétique [1]."

        response = self.client.post(
            reverse("studies:clinical-revision-request", args=(study.public_id,)),
            {
                "revision": study.revision,
                "source_excerpt": source_excerpt.replace("\n", "\r\n"),
                "selection_start": 0,
                "selection_end": len(source_excerpt),
                "request_kind": ClinicalRevisionProposal.RequestKind.REVISION,
                "instruction": "Alléger la forme sans modifier la citation.",
            },
        )

        self.assertRedirects(
            response,
            reverse("studies:clinical-report-preview", args=(study.public_id,)),
        )
        queue_revision.assert_called_once_with(
            organization=self.organization,
            study=study,
            actor=self.analyst,
            expected_revision=study.revision,
            source_excerpt=source_excerpt,
            selection_start=0,
            selection_end=len(source_excerpt),
            request_kind=ClinicalRevisionProposal.RequestKind.REVISION,
            instruction="Alléger la forme sans modifier la citation.",
        )

    @patch("allelefounder.studies.views.queue_clinical_revision")
    def test_clinical_revision_async_request_and_status_keep_the_page(
        self,
        queue_revision,
    ) -> None:
        study = Study.objects.create(
            organization=self.organization,
            created_by=self.analyst,
            code="SYNTH-ASYNC",
            name="Assistant asynchrone synthétique",
            assembly=Study.Assembly.GRCH38,
        )
        clinical_context = self._create_clinical_context_with_references(study, count=1)
        PersonalOpenAICredential.objects.create(
            user=self.analyst,
            encrypted_api_key="synthetic-encrypted-key",
            key_hint="test",
            status=PersonalOpenAICredential.Status.VERIFIED,
        )
        proposal = ClinicalRevisionProposal.objects.create(
            organization=self.organization,
            study=study,
            clinical_context=clinical_context,
            requested_by=self.analyst,
            source_description_sha256="0" * 64,
            source_excerpt="Description clinique",
            selection_start=0,
            selection_end=20,
            request_kind=ClinicalRevisionProposal.RequestKind.EXPLANATION,
            instruction="Expliquer simplement.",
        )
        task = ClinicalResearchTask.objects.create(
            organization=self.organization,
            study=study,
            clinical_context=clinical_context,
            revision_proposal=proposal,
            requested_by=self.analyst,
            action=ClinicalResearchTask.Action.EXPLAIN_EXCERPT,
            input_sha256="0" * 64,
            available_at=timezone.now(),
        )
        queue_revision.return_value = proposal
        self._activate(self.analyst, self.organization)

        response = self.client.post(
            reverse("studies:clinical-revision-request", args=(study.public_id,)),
            {
                "revision": study.revision,
                "source_excerpt": "Description clinique",
                "selection_start": 0,
                "selection_end": 20,
                "request_kind": ClinicalRevisionProposal.RequestKind.EXPLANATION,
                "instruction": "Expliquer simplement.",
            },
            HTTP_ACCEPT="application/json",
        )

        self.assertEqual(response.status_code, 202)
        response_payload = response.json()
        self.assertIn("Réponse en préparation", response_payload["content_html"])
        self.assertIn("clinical-revision-session", response_payload["content_html"])
        self.assertIn("js-clinical-assistant-thread", response_payload["content_html"])
        self.assertIn("js-clinical-revision-form", response_payload["content_html"])
        self.assertIn("clinical-assistance-spinner", response_payload["content_html"])
        self.assertIn("Expliquer simplement.", response_payload["content_html"])
        status_url = response_payload["status_url"]
        pending = self.client.get(status_url, HTTP_ACCEPT="application/json")
        self.assertEqual(pending.status_code, 202)
        self.assertTrue(pending.json()["is_active"])

        proposal.status = ClinicalRevisionProposal.Status.READY
        proposal.explanation_text = "Explication synthétique accessible."
        proposal.change_summary = "Définition générale."
        proposal.save()
        task.status = ClinicalResearchTask.Status.SUCCEEDED
        task.finished_at = timezone.now()
        task.save(update_fields=("status", "finished_at", "updated_at"))

        finished = self.client.get(status_url, HTTP_ACCEPT="application/json")
        self.assertEqual(finished.status_code, 200)
        self.assertFalse(finished.json()["is_active"])
        self.assertIn(
            "Explication synthétique accessible",
            finished.json()["content_html"],
        )
        self.assertIn(
            'class="clinical-assistant-response js-clinical-assistant-response"',
            finished.json()["content_html"],
        )
        self.assertNotIn("Définition générale.", finished.json()["content_html"])
        self.assertNotIn("Fermer l’explication", finished.json()["content_html"])
        self.assertLess(
            finished.json()["content_html"].find("Explication synthétique accessible"),
            finished.json()["content_html"].find("js-clinical-revision-form"),
        )
        self.assertEqual(finished.headers["Cache-Control"], "no-store")

    def test_clinical_revision_async_apply_updates_only_the_fragment(self) -> None:
        study = Study.objects.create(
            organization=self.organization,
            created_by=self.analyst,
            code="SYNTH-APPLY-ASYNC",
            name="Application asynchrone synthétique",
            assembly=Study.Assembly.GRCH38,
        )
        clinical_context = self._create_clinical_context_with_references(study, count=1)
        description = clinical_context.clinical_description
        proposal = ClinicalRevisionProposal.objects.create(
            organization=self.organization,
            study=study,
            clinical_context=clinical_context,
            requested_by=self.analyst,
            source_description_sha256=hashlib.sha256(description.encode()).hexdigest(),
            source_excerpt="clinique",
            selection_start=12,
            selection_end=20,
            request_kind=ClinicalRevisionProposal.RequestKind.REVISION,
            instruction="Alléger la forme.",
            proposed_text="médicale",
            change_summary="Terme remplacé.",
            status=ClinicalRevisionProposal.Status.READY,
        )
        self._activate(self.analyst, self.organization)

        response = self.client.post(
            reverse(
                "studies:clinical-revision-apply",
                args=(study.public_id, proposal.public_id),
            ),
            {"revision": study.revision},
            HTTP_ACCEPT="application/json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["state"],
            ClinicalRevisionProposal.Status.APPLIED,
        )
        self.assertEqual(
            response.json()["clinical_description"],
            "Description médicale synthétique et sourcée.",
        )
        self.assertIn("La correction a été appliquée", response.json()["content_html"])
        clinical_context.refresh_from_db()
        self.assertEqual(
            clinical_context.clinical_description,
            "Description médicale synthétique et sourcée.",
        )

    def test_clinical_revision_status_does_not_reveal_another_organization(
        self,
    ) -> None:
        other_context = StudyClinicalContext.objects.create(
            organization=self.other_organization,
            study=self.other_study,
            syndrome_name="Syndrome masqué",
            clinical_description="Description synthétique masquée.",
            updated_by=self.analyst,
        )
        proposal = ClinicalRevisionProposal.objects.create(
            organization=self.other_organization,
            study=self.other_study,
            clinical_context=other_context,
            requested_by=self.analyst,
            source_description_sha256="0" * 64,
            source_excerpt="Description",
            selection_start=0,
            selection_end=11,
            instruction="Expliquer.",
        )
        self._activate(self.analyst, self.organization)

        response = self.client.get(
            reverse(
                "studies:clinical-revision-status",
                args=(self.other_study.public_id, proposal.public_id),
            ),
            HTTP_ACCEPT="application/json",
        )

        self.assertEqual(response.status_code, 404)

    def test_reader_cannot_view_another_users_assistant_response(self) -> None:
        study = Study.objects.create(
            organization=self.organization,
            created_by=self.analyst,
            code="SYNTH-PRIVATE-HELP",
            name="Aide synthétique privée",
            assembly=Study.Assembly.GRCH38,
        )
        clinical_context = self._create_clinical_context_with_references(
            study,
            count=1,
        )
        proposal = ClinicalRevisionProposal.objects.create(
            organization=self.organization,
            study=study,
            clinical_context=clinical_context,
            requested_by=self.analyst,
            source_description_sha256="0" * 64,
            source_excerpt="Description clinique",
            selection_start=0,
            selection_end=20,
            request_kind=ClinicalRevisionProposal.RequestKind.EXPLANATION,
            instruction="Expliquer simplement.",
            explanation_text="Réponse personnelle synthétique.",
            status=ClinicalRevisionProposal.Status.READY,
        )
        self._activate(self.reader, self.organization)

        response = self.client.get(
            reverse(
                "studies:clinical-revision-status",
                args=(study.public_id, proposal.public_id),
            ),
            HTTP_ACCEPT="application/json",
        )

        self.assertEqual(response.status_code, 404)

    def test_synthesis_page_and_report_render_the_comparative_table(self) -> None:
        study = Study.objects.create(
            organization=self.organization,
            created_by=self.analyst,
            code="SYNTH-COMPARISON",
            name="Comparaison synthétique",
            assembly=Study.Assembly.GRCH38,
        )
        clinical_context = self._create_clinical_context_with_references(study, count=2)
        clinical_context.synthesis_outline = ["Périmètre", "Résultats", "Limites"]
        clinical_context.synthesis_comparative_tables = [
            {
                "title": "Comparaison des publications retenues",
                "columns": ["Publication", "Résultat clé"],
                "rows": [
                    ["PMC0000001", "Résultat synthétique A"],
                    ["PMC0000002", "Résultat synthétique B"],
                ],
            }
        ]
        clinical_context.save(
            update_fields=(
                "synthesis_outline",
                "synthesis_comparative_tables",
                "updated_at",
            )
        )
        self._activate(self.reader, self.organization)

        context_page = self.client.get(
            reverse("studies:context", args=(study.public_id,))
        )
        synthesis_page = self.client.get(
            reverse("studies:detail", args=(study.public_id,))
        )
        report_page = self.client.get(
            reverse("studies:clinical-report-preview", args=(study.public_id,))
        )

        self.assertNotContains(context_page, "Préparation documentaire")
        self.assertNotContains(context_page, "Plan de rédaction contrôlé")
        self.assertContains(synthesis_page, "Préparation documentaire")
        self.assertContains(synthesis_page, "Plan de rédaction contrôlé")
        self.assertContains(synthesis_page, "Comparaison des publications retenues")
        self.assertContains(report_page, "Tableaux de synthèse comparative")
        self.assertContains(report_page, "Résultat synthétique B")

    def test_preparation_preview_uses_unsaved_choices_without_mutation(self) -> None:
        study = Study.objects.create(
            organization=self.organization,
            created_by=self.analyst,
            code="SYNTH-PREVIEW",
            name="Prévisualisation synthétique",
            assembly=Study.Assembly.GRCH38,
        )
        self._activate(self.analyst, self.organization)

        response = self.client.post(
            reverse("studies:analysis-preparation-preview", args=(study.public_id,)),
            {
                "revision": study.revision,
                "inheritance_mode": StudyAnalysisPreparation.InheritanceMode.UNKNOWN,
                "variant_effect": StudyAnalysisPreparation.VariantEffect.ADDITIVE,
                "penetrance": StudyAnalysisPreparation.Penetrance.UNKNOWN,
                "selected_analyses": ["PHASING", "IBS_IBD"],
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Phasage des haplotypes")
        self.assertContains(response, "Partage IBS / IBD")
        self.assertContains(
            response,
            "Moteur : pipeline effet fondateur uniquement",
            count=2,
        )
        self.assertContains(response, "Cible")
        self.assertContains(response, "Familles")
        self.assertContains(response, "Groupes")
        self.assertContains(response, "Sources")
        self.assertContains(response, "Génotypes")
        self.assertContains(response, "Carte génétique")
        self.assertContains(response, "ne publie aucune tâche")
        self.assertFalse(StudyAnalysisPreparation.objects.filter(study=study).exists())

    def test_preparation_preview_does_not_reveal_another_organization(self) -> None:
        self._activate(self.analyst, self.organization)

        response = self.client.get(
            reverse(
                "studies:analysis-preparation-preview",
                args=(self.other_study.public_id,),
            )
        )

        self.assertEqual(response.status_code, 404)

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
        self.assertNotContains(response, "Historique du brouillon")

    def test_primary_study_page_renders_the_eight_action_navigation(self) -> None:
        study = Study.objects.create(
            organization=self.organization,
            created_by=self.analyst,
            code="SYNTH-WORKFLOW",
            name="Étude avec parcours synthétique",
            assembly=Study.Assembly.GRCH38,
        )
        self._activate(self.reader, self.organization)

        response = self.client.get(reverse("studies:context", args=(study.public_id,)))

        expected_urls = (
            reverse("studies:context", args=(study.public_id,)),
            reverse("studies:target", args=(study.public_id,)),
            reverse("studies:families", args=(study.public_id,)),
            reverse("studies:groups", args=(study.public_id,)),
            reverse("evidence:sources", args=(study.public_id,)),
            reverse("evidence:genotypes", args=(study.public_id,)),
            reverse("snapshots:review", args=(study.public_id,)),
            reverse("snapshots:freeze", args=(study.public_id,)),
        )
        self.assertContains(response, "Préparation étape 1")
        self.assertContains(
            response,
            'aria-label="Actions de préparation de l’étude"',
        )
        self.assertNotContains(
            response,
            "Définissez l’identité stable du projet et son assemblage de référence.",
        )
        self.assertContains(response, 'data-current="true"', count=1)
        self.assertContains(response, "Renseigné")
        self.assertContains(response, "Non renseigné")
        for expected_url in expected_urls:
            with self.subTest(expected_url=expected_url):
                self.assertContains(response, expected_url)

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
        self.assertContains(admin_response, "Identité administrative")
        self.assertContains(admin_response, "<dialog", html=False)
        self.assertContains(admin_response, "Créer et ouvrir le contexte")
        self.assertRedirects(
            reviewer_response,
            reverse("permission-denied"),
            target_status_code=403,
        )

    def test_invalid_study_creation_keeps_dialog_open_with_errors(self) -> None:
        self._activate(self.analyst, self.organization)

        response = self.client.post(
            reverse("studies:create"),
            {
                "code": "",
                "name": "Étude synthétique incomplète",
                "assembly": Study.Assembly.GRCH38,
                "description": "",
                "internal_reference": "",
                "functional_owner": "",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Identité administrative")
        self.assertContains(response, "Ce champ est obligatoire")
        self.assertContains(response, 'class="study-create-dialog"')
        self.assertTrue(response.context["show_creation_dialog"])
        self.assertFalse(
            Study.objects.filter(
                organization=self.organization,
                name="Étude synthétique incomplète",
            ).exists()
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
            response, reverse("studies:context", args=(study.public_id,))
        )
        self.assertEqual(study.created_by, superuser)

    def test_analyst_can_create_study_and_reach_context_step(self) -> None:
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
            response, reverse("studies:context", args=(study.public_id,))
        )

    def test_context_does_not_repeat_administrative_identity(self) -> None:
        study = Study.objects.create(
            organization=self.organization,
            created_by=self.analyst,
            code="SYNTH-CONTEXT",
            name="Étude synthétique",
            assembly=Study.Assembly.GRCH38,
        )
        self._activate(self.analyst, self.organization)

        response = self.client.get(reverse("studies:context", args=(study.public_id,)))

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Identité administrative de l’étude")
        self.assertNotContains(response, 'name="code"')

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
                "form_kind": "clinical",
                "clinical_action": "save",
                "revision": 1,
                "syndrome_name": "Syndrome synthétique",
                "gene_symbol": "GENE1",
                "phenotype_terms": "",
                "clinical_description": "Modification obsolète.",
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
