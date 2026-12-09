"""Tests des plans résolus, décisions humaines et lancements associés."""

import uuid

from allauth.account.models import EmailAddress
from allauth.mfa.models import Authenticator
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from allelefounder.accounts.models import Membership, Organization, User
from allelefounder.snapshots.models import SnapshotArtifact, StudySnapshot
from allelefounder.studies.models import Study, TargetVariant

from ..catalog import (
    publish_analysis_profile,
    publish_reference_asset,
    qualify_engine_release,
    qualify_reference_asset,
    withdraw_reference_asset,
)
from ..models import (
    AnalysisProfileVersion,
    AnalysisRun,
    EngineRelease,
    PlanApproval,
    ProfileEngineCompatibility,
    ReferenceAssetCompatibility,
    ReferenceAssetVersion,
    ResolvedAnalysisPlan,
)
from ..plans import PlanValidationError, decide_plan_component, prepare_resolved_plan
from ..services import AnalysisLaunchError, launch_analysis
from .test_catalog import (
    analyst_parameter_definitions,
    synthetic_base_configuration,
    synthetic_graph,
)


class ResolvedAnalysisPlanTests(TestCase):
    def setUp(self) -> None:
        self.organization = Organization.objects.create(name="Laboratoire Alpha")
        self.other_organization = Organization.objects.create(name="Laboratoire Beta")
        self.analyst = self._ready_user(
            "plan-analyst@example.test", self.organization, Membership.Role.ANALYST
        )
        self.reviewer = self._ready_user(
            "plan-reviewer@example.test", self.organization, Membership.Role.REVIEWER
        )
        self.other_reviewer = self._ready_user(
            "other-reviewer@example.test",
            self.other_organization,
            Membership.Role.REVIEWER,
        )
        self.study = Study.objects.create(
            organization=self.organization,
            created_by=self.analyst,
            code="SYNTH-PLAN",
            name="Plan synthétique",
            assembly=Study.Assembly.GRCH38,
        )
        TargetVariant.objects.create(
            study=self.study,
            assembly=self.study.assembly,
            gene="SYNTHETIC_GENE",
            chromosome=1,
            position_bp=100000,
            ref="A",
            alt="G",
            transcript="SYNTHETIC_TRANSCRIPT",
            hgvs_c="c.1A>G",
            project_variant_id="synthetic_GRCh38_1_100000_A_G",
        )
        self.snapshot = self._snapshot()
        self.profile = self._profile()
        self.engine_release = self._release()
        self.asset = self._reference_asset()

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

    def _snapshot(self) -> StudySnapshot:
        snapshot = StudySnapshot.objects.create(
            organization=self.organization,
            study=self.study,
            version=1,
            study_revision=self.study.revision,
            status=StudySnapshot.Status.CANDIDATE,
            validation_status=StudySnapshot.ValidationStatus.SIMULATED_VALID,
            review_digest="1" * 64,
            manifest_sha256="2" * 64,
            storage_prefix="snapshots/synthetic/plan",
            compiler_version="test",
            contract_version="1.1.0",
            created_by=self.analyst,
        )
        for index, name in enumerate(
            ("samples.tsv", "pipeline.yaml", "snapshot.manifest.json"), start=3
        ):
            SnapshotArtifact.objects.create(
                snapshot=snapshot,
                name=name,
                storage_key=f"synthetic/{name}",
                sha256=str(index) * 64,
                size_bytes=32,
                content_type="application/octet-stream",
            )
        approved_at = timezone.now()
        StudySnapshot.objects.filter(pk=snapshot.pk).update(
            status=StudySnapshot.Status.APPROVED,
            approved_by=self.analyst,
            approved_at=approved_at,
        )
        snapshot.status = StudySnapshot.Status.APPROVED
        snapshot.approved_by = self.analyst
        snapshot.approved_at = approved_at
        return snapshot

    def _profile(self) -> AnalysisProfileVersion:
        profile = AnalysisProfileVersion.objects.create(
            code="resolved-plan-profile",
            version="1.0.0",
            name="Profil de plan synthétique",
            configuration_schema_version="1.0.0",
            supported_assemblies=[Study.Assembly.GRCH38],
            graph_definition=synthetic_graph(),
            base_configuration=synthetic_base_configuration(),
            analyst_parameter_definitions=analyst_parameter_definitions(),
            created_by=self.analyst,
        )
        return publish_analysis_profile(profile=profile, actor=self.analyst)

    def _release(self) -> EngineRelease:
        engine_release = EngineRelease.objects.create(
            release_id="resolved-plan-engine-1.0.0",
            package_version="1.0.0",
            source_revision="a" * 40,
            scientific_image_digest=f"sha256:{'b' * 64}",
            configuration_schema_version="1.0.0",
            public_schemas_sha256="c" * 64,
            adapter_version="synthetic-adapter-1",
            external_tools={"python": "3.12.0", "plink": "not-executed"},
            created_by=self.analyst,
        )
        matrix = ProfileEngineCompatibility.objects.create(
            profile=self.profile,
            engine_release=engine_release,
            assembly=self.study.assembly,
        )
        matrix.full_clean()
        return qualify_engine_release(engine_release=engine_release, actor=self.analyst)

    def _reference_asset(self) -> ReferenceAssetVersion:
        asset = ReferenceAssetVersion.objects.create(
            code="resolved-plan-panel",
            version="2026.1",
            name="Panel synthétique pour plan",
            usage=ReferenceAssetVersion.Usage.PHASING_PANEL,
            assembly=self.study.assembly,
            provider="Fournisseur synthétique",
            population_scope=["SYNTHETIC_POPULATION"],
            sample_set_version="synthetic-samples-v1",
            sample_count=4,
            constituent_files=[
                {
                    "name": "synthetic.vcf.gz",
                    "media_type": "application/gzip",
                    "size_bytes": 64,
                    "sha256": "d" * 64,
                    "location_key": "synthetic-plan-vcf",
                }
            ],
            location_key="synthetic-plan-panel-2026.1",
            license_name="Licence synthétique",
            terms_summary="Tests synthétiques uniquement.",
            created_by=self.analyst,
        )
        asset = qualify_reference_asset(reference_asset=asset, actor=self.analyst)
        compatibility = ReferenceAssetCompatibility.objects.create(
            reference_asset=asset,
            profile_engine_compatibility=ProfileEngineCompatibility.objects.get(
                profile=self.profile, engine_release=self.engine_release
            ),
        )
        compatibility.full_clean()
        return publish_reference_asset(reference_asset=asset, actor=self.analyst)

    def _plan(self) -> ResolvedAnalysisPlan:
        return prepare_resolved_plan(
            organization=self.organization,
            snapshot=self.snapshot,
            profile=self.profile,
            engine_release=self.engine_release,
            reference_assets=[self.asset],
            analyst_options={
                "stages.synthetic_stage.parameters.message": "synthetic-plan"
            },
            actor=self.analyst,
        )

    def _approve(self, plan: ResolvedAnalysisPlan) -> None:
        digests = {
            PlanApproval.Kind.REGISTRY: plan.registry_sha256,
            PlanApproval.Kind.ASSIGNMENTS: plan.assignments_sha256,
            PlanApproval.Kind.GROUPS: plan.groups_sha256,
            PlanApproval.Kind.PLAN: plan.content_sha256,
        }
        for kind in PlanApproval.Kind.values:
            decide_plan_component(
                organization=self.organization,
                plan=plan,
                kind=kind,
                reviewed_sha256=digests[kind],
                verdict=PlanApproval.Verdict.APPROVED,
                justification="",
                actor=self.reviewer,
            )
            plan.refresh_from_db()

    def _activate(self, user: User, organization: Organization) -> None:
        self.client.force_login(user)
        session = self.client.session
        session["active_organization"] = str(organization.public_id)
        session.save()

    def test_plan_is_deterministic_and_separates_snapshot_from_configuration(
        self,
    ) -> None:
        first = self._plan()
        second = self._plan()

        self.assertEqual(first.content_sha256, second.content_sha256)
        self.assertEqual(first.snapshot, self.snapshot)
        self.assertEqual(first.status, ResolvedAnalysisPlan.Status.PENDING)
        self.assertEqual(
            first.reference_links.get().content_sha256, self.asset.content_sha256
        )
        self.assertNotEqual(first.configuration_sha256, self.snapshot.review_digest)
        self.assertTrue(first.pipeline_yaml.endswith("\n"))

    def test_exact_digest_order_and_separation_of_duties_are_required(self) -> None:
        plan = self._plan()
        with self.assertRaisesMessage(PlanValidationError, "ne peut pas l’approuver"):
            decide_plan_component(
                organization=self.organization,
                plan=plan,
                kind=PlanApproval.Kind.REGISTRY,
                reviewed_sha256=plan.registry_sha256,
                verdict=PlanApproval.Verdict.APPROVED,
                justification="",
                actor=self.analyst,
            )
        with self.assertRaisesMessage(PlanValidationError, "ne correspond plus"):
            decide_plan_component(
                organization=self.organization,
                plan=plan,
                kind=PlanApproval.Kind.REGISTRY,
                reviewed_sha256="0" * 64,
                verdict=PlanApproval.Verdict.APPROVED,
                justification="",
                actor=self.reviewer,
            )
        with self.assertRaisesMessage(PlanValidationError, "Approuvez d’abord"):
            decide_plan_component(
                organization=self.organization,
                plan=plan,
                kind=PlanApproval.Kind.PLAN,
                reviewed_sha256=plan.content_sha256,
                verdict=PlanApproval.Verdict.APPROVED,
                justification="",
                actor=self.reviewer,
            )

    def test_four_approvals_freeze_plan_and_enable_launch(self) -> None:
        plan = self._plan()
        with self.assertRaisesMessage(AnalysisLaunchError, "plan résolu approuvé"):
            launch_analysis(
                organization=self.organization,
                resolved_plan=plan,
                actor=self.analyst,
                launch_token=uuid.uuid4(),
                simulation_scenario=AnalysisRun.SimulationScenario.SUCCESS,
            )

        self._approve(plan)
        run, created = launch_analysis(
            organization=self.organization,
            resolved_plan=plan,
            actor=self.analyst,
            launch_token=uuid.uuid4(),
            simulation_scenario=AnalysisRun.SimulationScenario.SUCCESS,
        )

        plan.refresh_from_db()
        self.assertTrue(created)
        self.assertEqual(plan.status, ResolvedAnalysisPlan.Status.APPROVED)
        self.assertEqual(run.resolved_plan, plan)
        self.assertEqual(run.snapshot, plan.snapshot)
        self.assertEqual(run.configuration_sha256, plan.configuration_sha256)
        plan.pipeline_yaml = "rewritten: true\n"
        with self.assertRaisesMessage(Exception, "immuable"):
            plan.save()

    def test_rejection_is_immutable_and_requires_a_new_plan(self) -> None:
        plan = self._plan()
        decide_plan_component(
            organization=self.organization,
            plan=plan,
            kind=PlanApproval.Kind.REGISTRY,
            reviewed_sha256=plan.registry_sha256,
            verdict=PlanApproval.Verdict.REJECTED,
            justification="Le registre synthétique doit être corrigé.",
            actor=self.reviewer,
        )
        plan.refresh_from_db()

        self.assertEqual(plan.status, ResolvedAnalysisPlan.Status.REJECTED)
        with self.assertRaisesMessage(PlanValidationError, "plus en attente"):
            decide_plan_component(
                organization=self.organization,
                plan=plan,
                kind=PlanApproval.Kind.ASSIGNMENTS,
                reviewed_sha256=plan.assignments_sha256,
                verdict=PlanApproval.Verdict.APPROVED,
                justification="",
                actor=self.reviewer,
            )

    def test_withdrawn_catalog_contract_blocks_final_approval(self) -> None:
        plan = self._plan()
        for kind, digest in (
            (PlanApproval.Kind.REGISTRY, plan.registry_sha256),
            (PlanApproval.Kind.ASSIGNMENTS, plan.assignments_sha256),
            (PlanApproval.Kind.GROUPS, plan.groups_sha256),
        ):
            decide_plan_component(
                organization=self.organization,
                plan=plan,
                kind=kind,
                reviewed_sha256=digest,
                verdict=PlanApproval.Verdict.APPROVED,
                justification="",
                actor=self.reviewer,
            )
        withdraw_reference_asset(reference_asset=self.asset, actor=self.analyst)

        with self.assertRaisesMessage(PlanValidationError, "plus publiée"):
            decide_plan_component(
                organization=self.organization,
                plan=plan,
                kind=PlanApproval.Kind.PLAN,
                reviewed_sha256=plan.content_sha256,
                verdict=PlanApproval.Verdict.APPROVED,
                justification="",
                actor=self.reviewer,
            )

    def test_plan_views_are_tenant_isolated_and_show_approval_flow(self) -> None:
        plan = self._plan()
        self._activate(self.reviewer, self.organization)

        detail = self.client.get(
            reverse("analyses:plan-detail", args=(plan.public_id,))
        )
        prepare = self.client.get(
            reverse("analyses:plan-prepare", args=(self.snapshot.public_id,))
        )
        self._activate(self.other_reviewer, self.other_organization)
        hidden = self.client.get(
            reverse("analyses:plan-detail", args=(plan.public_id,))
        )

        self.assertContains(detail, "Approbations sur empreintes exactes")
        self.assertContains(detail, plan.registry_sha256)
        self.assertRedirects(
            prepare, reverse("permission-denied"), target_status_code=403
        )
        self.assertEqual(hidden.status_code, 404)

    def test_analyst_prepares_plan_from_only_compatible_catalog_choices(self) -> None:
        self._activate(self.analyst, self.organization)
        url = reverse("analyses:plan-prepare", args=(self.snapshot.public_id,))

        selection = self.client.get(
            url,
            {"profile": self.profile.pk, "engine_release": self.engine_release.pk},
        )
        response = self.client.post(
            url,
            {
                "profile": self.profile.pk,
                "engine_release": self.engine_release.pk,
                "references": [self.asset.pk],
                "analyst_options_json": "{}",
            },
        )
        plan = ResolvedAnalysisPlan.objects.get()

        self.assertContains(selection, self.asset.code)
        self.assertNotContains(selection, 'name="url"')
        self.assertNotContains(selection, 'name="path"')
        self.assertRedirects(
            response, reverse("analyses:plan-detail", args=(plan.public_id,))
        )
