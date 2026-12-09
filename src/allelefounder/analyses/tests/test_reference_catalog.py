"""Tests du catalogue synthétique de références externes."""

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
    publish_reference_asset,
    qualify_engine_release,
    qualify_reference_asset,
    resolve_reference_selection,
    withdraw_reference_asset,
)
from ..models import (
    AnalysisProfileVersion,
    EngineRelease,
    ProfileEngineCompatibility,
    ReferenceAssetCompatibility,
    ReferenceAssetVersion,
)
from ..selectors import compatible_reference_assets
from .test_catalog import (
    analyst_parameter_definitions,
    synthetic_base_configuration,
    synthetic_graph,
)


class ReferenceCatalogTests(TestCase):
    def setUp(self) -> None:
        self.user = User.objects.create_user(
            "references@example.test", "long-test-password-2026"
        )
        self.organization = Organization.objects.create(name="Laboratoire Alpha")
        self.other_organization = Organization.objects.create(name="Laboratoire Beta")
        Membership.objects.create(
            user=self.user,
            organization=self.organization,
            role=Membership.Role.ANALYST,
        )

    def _published_profile(
        self, *, code: str = "synthetic-reference-profile"
    ) -> AnalysisProfileVersion:
        profile = AnalysisProfileVersion.objects.create(
            code=code,
            version="1.0.0",
            name="Profil synthétique avec référence",
            configuration_schema_version="1.0.0",
            supported_assemblies=[Study.Assembly.GRCH38],
            graph_definition=synthetic_graph(),
            base_configuration=synthetic_base_configuration(),
            analyst_parameter_definitions=analyst_parameter_definitions(),
            created_by=self.user,
        )
        return publish_analysis_profile(profile=profile, actor=self.user)

    def _qualified_release(
        self,
        profile: AnalysisProfileVersion,
        *,
        release_id: str = "synthetic-reference-engine-0.1.0",
    ) -> EngineRelease:
        engine_release = EngineRelease.objects.create(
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
        compatibility = ProfileEngineCompatibility(
            profile=profile,
            engine_release=engine_release,
            assembly=Study.Assembly.GRCH38,
        )
        compatibility.full_clean()
        compatibility.save()
        return qualify_engine_release(engine_release=engine_release, actor=self.user)

    def _asset(
        self,
        *,
        code: str = "synthetic-phasing-panel",
        constituent_files: list[dict[str, object]] | None = None,
    ) -> ReferenceAssetVersion:
        return ReferenceAssetVersion.objects.create(
            code=code,
            version="2026.1",
            name="Panel synthétique minuscule",
            description="Métadonnées synthétiques sans fichier scientifique réel.",
            usage=ReferenceAssetVersion.Usage.PHASING_PANEL,
            assembly=Study.Assembly.GRCH38,
            provider="Fournisseur synthétique",
            population_scope=["SYNTHETIC_POPULATION"],
            sample_set_version="synthetic-samples-v1",
            sample_count=4,
            constituent_files=constituent_files
            or [
                {
                    "name": "synthetic-panel.vcf.gz",
                    "media_type": "application/gzip",
                    "size_bytes": 128,
                    "sha256": "d" * 64,
                    "location_key": "synthetic-panel-vcf-v1",
                },
                {
                    "name": "synthetic-panel.vcf.gz.tbi",
                    "media_type": "application/octet-stream",
                    "size_bytes": 64,
                    "sha256": "e" * 64,
                    "location_key": "synthetic-panel-index-v1",
                },
            ],
            location_key=f"catalog-{code}-2026.1",
            license_name="Licence synthétique de test",
            terms_summary="Usage limité aux validations entièrement synthétiques.",
            created_by=self.user,
        )

    def _published_asset(
        self,
        profile: AnalysisProfileVersion,
        engine_release: EngineRelease,
        *,
        code: str = "synthetic-phasing-panel",
    ) -> ReferenceAssetVersion:
        asset = qualify_reference_asset(
            reference_asset=self._asset(code=code), actor=self.user
        )
        matrix = ProfileEngineCompatibility.objects.get(
            profile=profile,
            engine_release=engine_release,
            assembly=Study.Assembly.GRCH38,
        )
        compatibility = ReferenceAssetCompatibility(
            reference_asset=asset,
            profile_engine_compatibility=matrix,
        )
        compatibility.full_clean()
        compatibility.save()
        return publish_reference_asset(reference_asset=asset, actor=self.user)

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

    def test_qualification_rejects_urls_paths_and_invalid_hashes(self) -> None:
        invalid_files = [
            {
                "name": "../panel.vcf.gz",
                "media_type": "application/gzip",
                "size_bytes": 128,
                "sha256": "not-a-sha256",
                "location_key": "https://example.test/panel",
            }
        ]
        asset = self._asset(constituent_files=invalid_files)

        with self.assertRaisesMessage(CatalogValidationError, "chemin interdit"):
            qualify_reference_asset(reference_asset=asset, actor=self.user)

        asset.refresh_from_db()
        self.assertEqual(asset.status, ReferenceAssetVersion.Status.DRAFT)
        self.assertEqual(asset.manifest_sha256, "")

    def test_publication_requires_an_exact_qualified_compatibility(self) -> None:
        profile = self._published_profile()
        engine_release = self._qualified_release(profile)
        asset = qualify_reference_asset(reference_asset=self._asset(), actor=self.user)

        with self.assertRaisesMessage(CatalogValidationError, "au moins une"):
            publish_reference_asset(reference_asset=asset, actor=self.user)

        matrix = ProfileEngineCompatibility.objects.get(
            profile=profile, engine_release=engine_release
        )
        compatibility = ReferenceAssetCompatibility(
            reference_asset=asset,
            profile_engine_compatibility=matrix,
        )
        compatibility.full_clean()
        compatibility.save()
        published = publish_reference_asset(reference_asset=asset, actor=self.user)

        self.assertEqual(published.status, ReferenceAssetVersion.Status.PUBLISHED)
        self.assertEqual(len(published.manifest_sha256), 64)
        self.assertEqual(len(published.content_sha256), 64)

    def test_resolution_is_deterministic_and_contains_only_logical_locations(
        self,
    ) -> None:
        profile = self._published_profile()
        engine_release = self._qualified_release(profile)
        asset = self._published_asset(profile, engine_release)

        first = resolve_reference_selection(
            profile=profile,
            engine_release=engine_release,
            assembly=Study.Assembly.GRCH38,
            reference_assets=[asset],
        )
        second = resolve_reference_selection(
            profile=profile,
            engine_release=engine_release,
            assembly=Study.Assembly.GRCH38,
            reference_assets=[asset],
        )

        self.assertEqual(first, second)
        self.assertEqual(len(first.sha256), 64)
        serialized = str(first.document)
        self.assertNotIn("https://", serialized)
        self.assertNotIn("/Users/", serialized)
        self.assertIn(asset.content_sha256, serialized)
        self.assertIn("synthetic-panel-vcf-v1", serialized)

    def test_selector_excludes_assets_for_another_release(self) -> None:
        profile = self._published_profile()
        engine_release = self._qualified_release(profile)
        other_release = self._qualified_release(
            profile, release_id="synthetic-reference-engine-0.2.0"
        )
        asset = self._published_asset(profile, engine_release)

        matching = compatible_reference_assets(
            profile=profile,
            engine_release=engine_release,
            assembly=Study.Assembly.GRCH38,
        )
        incompatible = compatible_reference_assets(
            profile=profile,
            engine_release=other_release,
            assembly=Study.Assembly.GRCH38,
        )

        self.assertQuerySetEqual(matching, [asset])
        self.assertFalse(incompatible.exists())
        with self.assertRaisesMessage(CatalogValidationError, "pas compatible"):
            resolve_reference_selection(
                profile=profile,
                engine_release=other_release,
                assembly=Study.Assembly.GRCH38,
                reference_assets=[asset],
            )

    def test_withdrawal_preserves_hashes_and_compatibility(self) -> None:
        profile = self._published_profile()
        engine_release = self._qualified_release(profile)
        asset = self._published_asset(profile, engine_release)
        manifest_sha256 = asset.manifest_sha256
        content_sha256 = asset.content_sha256

        asset.name = "Réécriture interdite"
        with self.assertRaisesMessage(ValidationError, "ne peut pas être réécrite"):
            asset.save()
        asset.refresh_from_db()
        withdraw_reference_asset(reference_asset=asset, actor=self.user)
        asset.refresh_from_db()

        self.assertEqual(asset.status, ReferenceAssetVersion.Status.WITHDRAWN)
        self.assertEqual(asset.manifest_sha256, manifest_sha256)
        self.assertEqual(asset.content_sha256, content_sha256)
        self.assertTrue(asset.compatibilities.exists())
        with self.assertRaisesMessage(ValidationError, "doit être conservée"):
            asset.delete()

    def test_catalog_page_proposes_only_the_exact_compatible_assets(self) -> None:
        profile = self._published_profile()
        engine_release = self._qualified_release(profile)
        other_release = self._qualified_release(
            profile, release_id="synthetic-reference-engine-0.2.0"
        )
        asset = self._published_asset(profile, engine_release)
        self._activate()

        response = self.client.get(
            reverse("analyses:catalog"),
            {
                "profile": profile.pk,
                "engine_release": engine_release.pk,
                "assembly": Study.Assembly.GRCH38,
            },
        )
        other_response = self.client.get(
            reverse("analyses:catalog"),
            {
                "profile": profile.pk,
                "engine_release": other_release.pk,
                "assembly": Study.Assembly.GRCH38,
            },
        )

        self.assertContains(response, asset.code)
        self.assertNotContains(other_response, asset.code)
        self.assertNotContains(response, self.other_organization.name)
        self.assertNotContains(response, 'name="url"')
        self.assertNotContains(response, 'name="path"')
