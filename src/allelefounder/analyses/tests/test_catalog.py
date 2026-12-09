"""Tests du catalogue global de profils et releases moteur."""

from __future__ import annotations

from allauth.account.models import EmailAddress
from allauth.mfa.models import Authenticator
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from allelefounder.accounts.models import Membership, Organization, User
from allelefounder.studies.models import Study

from ..catalog import (
    CatalogValidationError,
    publish_analysis_profile,
    qualify_engine_release,
    resolve_profile_configuration,
    withdraw_analysis_profile,
    withdraw_engine_release,
)
from ..models import (
    AnalysisProfileVersion,
    EngineRelease,
    ProfileEngineCompatibility,
)


def synthetic_base_configuration() -> dict[str, object]:
    """Retourne un contrat synthétique complet sans chemin ni outil réel."""
    return {
        "schema_version": "1.0.0",
        "project": {"project_id": "synthetic_profile", "assembly": "GRCh38"},
        "target": {
            "gene": "SYNTHETIC_GENE",
            "chromosome": 1,
            "position_bp": 100000,
            "ref": "A",
            "alt": "G",
            "transcript": "SYNTHETIC_TRANSCRIPT",
            "project_variant_id": "synthetic_GRCh38_1_100000_A_G",
            "rsid": None,
        },
        "inputs": {
            "acpa_samples_dir": None,
            "sample_metadata": None,
            "target_variant_metadata": None,
            "target_variant_genotypes": None,
            "genetic_map": None,
            "genetic_map_catalog": None,
            "reference_panel_catalog": None,
        },
        "tools": {
            "plink": None,
            "king": None,
            "bcftools": None,
            "rscript": None,
            "phasing_adapter": None,
            "local_ibd_adapter": None,
            "explicit_ibd_adapters": None,
        },
        "policies": {
            "overwrite_inputs": False,
            "allow_clinical_genotype_inference": False,
            "pseudonymize_figures": True,
            "stop_on_critical_warning": True,
        },
        "stages": {
            "initialize_run": {"enabled": True, "parameters": {}},
            "synthetic_stage": {
                "enabled": True,
                "parameters": {"message": "synthetic-orchestrator-ok"},
            },
        },
    }


def synthetic_graph() -> dict[str, object]:
    return {
        "stages": [
            {
                "stage_id": "initialize_run",
                "label": "Initialiser le run",
                "position": 1,
                "critical": True,
                "depends_on": [],
            },
            {
                "stage_id": "synthetic_stage",
                "label": "Exécuter le contrôle synthétique",
                "position": 2,
                "critical": True,
                "depends_on": ["initialize_run"],
            },
        ]
    }


def analyst_parameter_definitions() -> list[dict[str, object]]:
    return [
        {
            "path": "stages.synthetic_stage.parameters.message",
            "label": "Message synthétique",
            "help_text": "Valeur de test sans donnée scientifique.",
            "type": "string",
            "required": False,
            "minimum": 1,
            "maximum": 80,
        }
    ]


class AnalysisCatalogTests(TestCase):
    def setUp(self) -> None:
        self.user = User.objects.create_user(
            "platform@example.test", "long-test-password-2026"
        )
        self.organization = Organization.objects.create(name="Laboratoire Alpha")
        self.other_organization = Organization.objects.create(name="Laboratoire Beta")
        Membership.objects.create(
            user=self.user,
            organization=self.organization,
            role=Membership.Role.ANALYST,
        )

    def _profile(
        self,
        *,
        code: str = "synthetic-core",
        version: str = "1.0.0",
        graph: dict[str, object] | None = None,
    ) -> AnalysisProfileVersion:
        return AnalysisProfileVersion.objects.create(
            code=code,
            version=version,
            name="Profil synthétique minimal",
            configuration_schema_version="1.0.0",
            supported_assemblies=[Study.Assembly.GRCH38],
            graph_definition=graph or synthetic_graph(),
            base_configuration=synthetic_base_configuration(),
            analyst_parameter_definitions=analyst_parameter_definitions(),
            created_by=self.user,
        )

    def _published_profile(self) -> AnalysisProfileVersion:
        return publish_analysis_profile(profile=self._profile(), actor=self.user)

    def _release(self, *, release_id: str = "synthetic-engine-0.1.0") -> EngineRelease:
        return EngineRelease.objects.create(
            release_id=release_id,
            package_version="0.1.0",
            source_revision="a" * 40,
            scientific_image_digest=f"sha256:{'b' * 64}",
            configuration_schema_version="1.0.0",
            public_schemas_sha256="c" * 64,
            adapter_version="synthetic-adapter-1",
            external_tools={"python": "3.12.0", "plink": "not-executed"},
            created_by=self.user,
        )

    def _qualified_release(self, profile: AnalysisProfileVersion) -> EngineRelease:
        engine_release = self._release()
        compatibility = ProfileEngineCompatibility(
            profile=profile,
            engine_release=engine_release,
            assembly=Study.Assembly.GRCH38,
        )
        compatibility.full_clean()
        compatibility.save()
        return qualify_engine_release(
            engine_release=engine_release,
            actor=self.user,
        )

    def _activate(self) -> None:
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
        self.client.force_login(self.user)
        session = self.client.session
        session["active_organization"] = str(self.organization.public_id)
        session.save()

    def test_published_profile_and_qualified_release_resolve_complete_config(
        self,
    ) -> None:
        profile = self._published_profile()
        engine_release = self._qualified_release(profile)

        first = resolve_profile_configuration(
            profile=profile,
            engine_release=engine_release,
            assembly=Study.Assembly.GRCH38,
            trusted_context={
                "project": {
                    "project_id": "synthetic_study_001",
                    "assembly": "GRCh38",
                }
            },
            analyst_options={
                "stages.synthetic_stage.parameters.message": "synthetic-safe"
            },
        )
        second = resolve_profile_configuration(
            profile=profile,
            engine_release=engine_release,
            assembly=Study.Assembly.GRCH38,
            trusted_context={
                "project": {
                    "project_id": "synthetic_study_001",
                    "assembly": "GRCh38",
                }
            },
            analyst_options={
                "stages.synthetic_stage.parameters.message": "synthetic-safe"
            },
        )

        self.assertEqual(first.document, second.document)
        self.assertEqual(first.sha256, second.sha256)
        self.assertEqual(len(first.sha256), 64)
        self.assertEqual(
            first.document["stages"]["synthetic_stage"]["parameters"]["message"],
            "synthetic-safe",
        )
        self.assertEqual(profile.status, AnalysisProfileVersion.Status.PUBLISHED)
        self.assertEqual(engine_release.status, EngineRelease.Status.QUALIFIED)

    def test_graph_with_missing_dependency_or_cycle_cannot_be_published(self) -> None:
        missing = synthetic_graph()
        missing["stages"][1]["depends_on"] = ["unknown_stage"]
        with self.assertRaisesMessage(CatalogValidationError, "dépendance absente"):
            publish_analysis_profile(
                profile=self._profile(graph=missing),
                actor=self.user,
            )

        cyclic = synthetic_graph()
        cyclic["stages"][0]["depends_on"] = ["synthetic_stage"]
        with self.assertRaisesMessage(CatalogValidationError, "cycle"):
            publish_analysis_profile(
                profile=self._profile(code="synthetic-cycle", graph=cyclic),
                actor=self.user,
            )

    def test_unknown_or_out_of_bounds_analyst_option_is_rejected(self) -> None:
        profile = self._published_profile()
        engine_release = self._qualified_release(profile)
        context = {
            "project": {
                "project_id": "synthetic_study_001",
                "assembly": "GRCh38",
            }
        }

        with self.assertRaisesMessage(CatalogValidationError, "n’est pas autorisé"):
            resolve_profile_configuration(
                profile=profile,
                engine_release=engine_release,
                assembly=Study.Assembly.GRCH38,
                trusted_context=context,
                analyst_options={"tools.plink": "arbitrary-command"},
            )
        with self.assertRaisesMessage(CatalogValidationError, "trop long"):
            resolve_profile_configuration(
                profile=profile,
                engine_release=engine_release,
                assembly=Study.Assembly.GRCH38,
                trusted_context=context,
                analyst_options={"stages.synthetic_stage.parameters.message": "x" * 81},
            )

    def test_release_requires_a_published_compatible_profile(self) -> None:
        engine_release = self._release()
        with self.assertRaisesMessage(
            CatalogValidationError, "au moins une compatibilité"
        ):
            qualify_engine_release(engine_release=engine_release, actor=self.user)

        draft_profile = self._profile()
        compatibility = ProfileEngineCompatibility(
            profile=draft_profile,
            engine_release=engine_release,
            assembly=Study.Assembly.GRCH38,
        )
        with self.assertRaisesMessage(ValidationError, "profil doit être publié"):
            compatibility.full_clean()

    def test_withdrawal_preserves_published_hashes_and_compatibility(self) -> None:
        profile = self._published_profile()
        engine_release = self._qualified_release(profile)
        profile_hash = profile.content_sha256
        release_hash = engine_release.content_sha256

        profile.name = "Réécriture interdite"
        with self.assertRaisesMessage(ValidationError, "ne peut pas être réécrite"):
            profile.save()
        profile.refresh_from_db()
        engine_release.package_version = "9.9.9"
        with self.assertRaisesMessage(ValidationError, "ne peut pas être réécrite"):
            engine_release.save()
        engine_release.refresh_from_db()

        withdraw_engine_release(engine_release=engine_release, actor=self.user)
        withdraw_analysis_profile(profile=profile, actor=self.user)
        profile.refresh_from_db()
        engine_release.refresh_from_db()

        self.assertEqual(profile.status, AnalysisProfileVersion.Status.WITHDRAWN)
        self.assertEqual(engine_release.status, EngineRelease.Status.WITHDRAWN)
        self.assertEqual(profile.content_sha256, profile_hash)
        self.assertEqual(engine_release.content_sha256, release_hash)
        with self.assertRaisesMessage(ValidationError, "doit être conservée"):
            profile.delete()
        with self.assertRaisesMessage(ValidationError, "doit être conservée"):
            engine_release.delete()
        self.assertTrue(
            ProfileEngineCompatibility.objects.filter(
                profile=profile,
                engine_release=engine_release,
                assembly=Study.Assembly.GRCH38,
            ).exists()
        )

    def test_catalog_page_shows_only_current_global_versions(self) -> None:
        profile = self._published_profile()
        engine_release = self._qualified_release(profile)
        self._profile(code="hidden-draft")
        self._release(release_id="hidden-draft-release")
        self._activate()

        response = self.client.get(reverse("analyses:catalog"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, profile.code)
        self.assertContains(response, engine_release.release_id)
        self.assertNotContains(response, "hidden-draft")
        self.assertNotContains(response, "hidden-draft-release")
        self.assertNotContains(response, self.other_organization.name)
        self.assertContains(response, reverse("guides-app:analysis-catalog"))
