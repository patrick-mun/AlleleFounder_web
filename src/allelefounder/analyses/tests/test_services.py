"""Tests d'idempotence, reprise, perte de worker et isolation des analyses."""

from __future__ import annotations

import hashlib
import tempfile
import threading
import uuid
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from allauth.account.models import EmailAddress
from allauth.mfa.models import Authenticator
from django.core.exceptions import ValidationError
from django.db import DatabaseError, close_old_connections
from django.test import TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone

from allelefounder.accounts.models import Membership, Organization, User
from allelefounder.snapshots.models import SnapshotArtifact, StudySnapshot
from allelefounder.studies.models import Study

from ..models import (
    AnalysisProfileVersion,
    AnalysisRun,
    AnalysisStep,
    AnalysisTask,
    EngineRelease,
    ResolvedAnalysisPlan,
)
from ..services import (
    claim_next_analysis_task,
    execute_claimed_analysis_task,
    launch_analysis,
    request_analysis_resume,
)


def approved_synthetic_plan(
    *, organization: Organization, snapshot: StudySnapshot, actor: User, suffix: str
) -> ResolvedAnalysisPlan:
    """Crée le contrat minimal d'un plan déjà revu pour les tests du worker."""
    profile = AnalysisProfileVersion.objects.create(
        code=f"worker-profile-{suffix}",
        version="1.0.0",
        name="Profil worker synthétique",
        status=AnalysisProfileVersion.Status.PUBLISHED,
        configuration_schema_version="1.0.0",
        supported_assemblies=[snapshot.study.assembly],
        graph_definition={"stages": []},
        base_configuration={},
        analyst_parameter_definitions=[],
        content_sha256="1" * 64,
        created_by=actor,
        published_by=actor,
        published_at=timezone.now(),
    )
    engine_release = EngineRelease.objects.create(
        release_id=f"worker-release-{suffix}",
        package_version="1.0.0",
        source_revision="2" * 40,
        scientific_image_digest=f"sha256:{'3' * 64}",
        configuration_schema_version="1.0.0",
        public_schemas_sha256="4" * 64,
        adapter_version="simulated-adapter/1",
        external_tools={"synthetic": "not-executed"},
        status=EngineRelease.Status.QUALIFIED,
        content_sha256="5" * 64,
        created_by=actor,
        qualified_by=actor,
        qualified_at=timezone.now(),
    )
    return ResolvedAnalysisPlan.objects.create(
        organization=organization,
        study=snapshot.study,
        snapshot=snapshot,
        profile=profile,
        engine_release=engine_release,
        assembly=snapshot.study.assembly,
        analyst_options={},
        resolved_configuration={},
        pipeline_yaml="{}\n",
        reference_manifest={},
        registry_sha256="6" * 64,
        assignments_sha256="7" * 64,
        groups_sha256="8" * 64,
        configuration_sha256="9" * 64,
        references_sha256="a" * 64,
        content_sha256="b" * 64,
        status=ResolvedAnalysisPlan.Status.APPROVED,
        created_by=actor,
        approved_by=actor,
        approved_at=timezone.now(),
    )


class AnalysisServiceTests(TestCase):
    def setUp(self) -> None:
        self.storage = tempfile.TemporaryDirectory()
        self.addCleanup(self.storage.cleanup)
        settings_override = self.settings(SNAPSHOT_STORAGE_ROOT=self.storage.name)
        settings_override.enable()
        self.addCleanup(settings_override.disable)
        self.organization = Organization.objects.create(name="Laboratoire Alpha")
        self.other_organization = Organization.objects.create(name="Laboratoire Beta")
        self.user = self._ready_user(
            email="analyst@example.test",
            organization=self.organization,
            role=Membership.Role.ANALYST,
        )
        self.reader = self._ready_user(
            email="reader@example.test",
            organization=self.organization,
            role=Membership.Role.READER,
        )
        self.study = Study.objects.create(
            organization=self.organization,
            created_by=self.user,
            code="SYNTH-RUN",
            name="Analyse synthétique",
            assembly=Study.Assembly.GRCH38,
        )
        self.snapshot = self._approved_snapshot(
            organization=self.organization,
            study=self.study,
            version=1,
        )
        other_study = Study.objects.create(
            organization=self.other_organization,
            created_by=self.user,
            code="HIDDEN-RUN",
            name="Analyse masquée",
            assembly=Study.Assembly.GRCH38,
        )
        self.other_snapshot = self._approved_snapshot(
            organization=self.other_organization,
            study=other_study,
            version=1,
        )
        self.plan = approved_synthetic_plan(
            organization=self.organization,
            snapshot=self.snapshot,
            actor=self.user,
            suffix="primary",
        )
        self.other_plan = approved_synthetic_plan(
            organization=self.other_organization,
            snapshot=self.other_snapshot,
            actor=self.user,
            suffix="hidden",
        )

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

    def _approved_snapshot(
        self, *, organization: Organization, study: Study, version: int
    ) -> StudySnapshot:
        snapshot = StudySnapshot.objects.create(
            organization=organization,
            study=study,
            version=version,
            study_revision=study.revision,
            status=StudySnapshot.Status.CANDIDATE,
            validation_status=StudySnapshot.ValidationStatus.SIMULATED_VALID,
            review_digest="a" * 64,
            manifest_sha256="",
            storage_prefix=f"snapshots/{organization.public_id}/{study.public_id}",
            compiler_version="test",
            contract_version="test",
            created_by=self.user,
        )
        content = b'{"synthetic":true}\n'
        storage_key = (
            f"snapshots/{organization.public_id}/{study.public_id}/"
            f"{snapshot.public_id}/snapshot.manifest.json"
        )
        destination = Path(self.storage.name, storage_key)
        destination.parent.mkdir(parents=True)
        destination.write_bytes(content)
        digest = hashlib.sha256(content).hexdigest()
        SnapshotArtifact.objects.create(
            snapshot=snapshot,
            name="snapshot.manifest.json",
            storage_key=storage_key,
            sha256=digest,
            size_bytes=len(content),
            content_type="application/json",
        )
        approved_at = timezone.now()
        StudySnapshot.objects.filter(pk=snapshot.pk).update(
            manifest_sha256=digest,
            status=StudySnapshot.Status.APPROVED,
            approved_by=self.user,
            approved_at=approved_at,
        )
        snapshot.manifest_sha256 = digest
        snapshot.status = StudySnapshot.Status.APPROVED
        snapshot.approved_by = self.user
        snapshot.approved_at = approved_at
        return snapshot

    def _launch(self, scenario: str = AnalysisRun.SimulationScenario.SUCCESS):
        return launch_analysis(
            organization=self.organization,
            resolved_plan=self.plan,
            actor=self.user,
            launch_token=uuid.uuid4(),
            simulation_scenario=scenario,
        )[0]

    def _activate(self, user: User, organization: Organization) -> None:
        self.client.force_login(user)
        session = self.client.session
        session["active_organization"] = str(organization.public_id)
        session.save()

    def test_duplicate_launch_token_reuses_the_same_run_and_task(self) -> None:
        token = uuid.uuid4()
        first, first_created = launch_analysis(
            organization=self.organization,
            resolved_plan=self.plan,
            actor=self.user,
            launch_token=token,
            simulation_scenario=AnalysisRun.SimulationScenario.SUCCESS,
        )
        second, second_created = launch_analysis(
            organization=self.organization,
            resolved_plan=self.plan,
            actor=self.user,
            launch_token=token,
            simulation_scenario=AnalysisRun.SimulationScenario.SUCCESS,
        )

        self.assertTrue(first_created)
        self.assertFalse(second_created)
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(AnalysisRun.objects.count(), 1)
        self.assertEqual(AnalysisTask.objects.count(), 1)

    def test_successful_worker_delivery_is_idempotent(self) -> None:
        run = self._launch()
        claim = claim_next_analysis_task()

        self.assertIsNotNone(claim)
        assert claim is not None
        self.assertTrue(execute_claimed_analysis_task(claim))
        self.assertFalse(execute_claimed_analysis_task(claim))

        run.refresh_from_db()
        self.assertEqual(run.status, AnalysisRun.Status.SUCCEEDED)
        self.assertEqual(run.attempt_count, 1)
        self.assertEqual(run.attempts.count(), 1)
        self.assertEqual(
            list(run.steps.values_list("engine_stage_id", flat=True)),
            [
                "snapshot-integrity",
                "contract-validation",
                "pipeline-simulation",
                "manifest-publication",
            ],
        )
        self.assertFalse(
            run.steps.exclude(status=AnalysisStep.Status.SUCCEEDED).exists()
        )
        with self.assertRaises(ValidationError):
            request_analysis_resume(
                organization=self.organization,
                analysis_run=run,
                actor=self.user,
            )

    def test_failed_run_can_resume_without_losing_first_attempt(self) -> None:
        run = self._launch(AnalysisRun.SimulationScenario.FAILURE)
        first_claim = claim_next_analysis_task()
        assert first_claim is not None
        execute_claimed_analysis_task(first_claim)
        run.refresh_from_db()
        self.assertEqual(run.status, AnalysisRun.Status.FAILED)
        self.assertEqual(run.error_code, "SIMULATED_ENGINE_FAILURE")

        request_analysis_resume(
            organization=self.organization,
            analysis_run=run,
            actor=self.user,
        )
        second_claim = claim_next_analysis_task()
        assert second_claim is not None
        execute_claimed_analysis_task(second_claim)

        run.refresh_from_db()
        self.assertEqual(run.status, AnalysisRun.Status.SUCCEEDED)
        self.assertEqual(run.attempt_count, 2)
        self.assertEqual(list(run.attempts.values_list("number", flat=True)), [1, 2])

    def test_blocked_and_timeout_scenarios_remain_distinct(self) -> None:
        blocked = self._launch(AnalysisRun.SimulationScenario.BLOCKED)
        claim = claim_next_analysis_task()
        assert claim is not None
        execute_claimed_analysis_task(claim)
        blocked.refresh_from_db()

        timed_out = self._launch(AnalysisRun.SimulationScenario.TIMEOUT)
        claim = claim_next_analysis_task()
        assert claim is not None
        execute_claimed_analysis_task(claim)
        timed_out.refresh_from_db()

        self.assertEqual(blocked.status, AnalysisRun.Status.BLOCKED)
        self.assertEqual(blocked.error_code, "SIMULATED_CONTRACT_BLOCK")
        self.assertEqual(timed_out.status, AnalysisRun.Status.FAILED)
        self.assertEqual(timed_out.error_code, "SIMULATED_TIMEOUT")

    def test_expired_worker_lease_is_reclaimed_and_stale_delivery_is_ignored(
        self,
    ) -> None:
        run = self._launch()
        stale_claim = claim_next_analysis_task()
        assert stale_claim is not None
        AnalysisTask.objects.filter(analysis_run=run).update(
            lease_expires_at=timezone.now() - timedelta(seconds=1)
        )

        current_claim = claim_next_analysis_task()
        assert current_claim is not None

        self.assertFalse(execute_claimed_analysis_task(stale_claim))
        self.assertTrue(execute_claimed_analysis_task(current_claim))
        run.refresh_from_db()
        self.assertEqual(run.status, AnalysisRun.Status.SUCCEEDED)
        self.assertEqual(run.task.delivery_count, 2)

    def test_unavailable_snapshot_storage_fails_safely(self) -> None:
        run = self._launch()
        artifact = self.snapshot.artifacts.get()
        Path(self.storage.name, artifact.storage_key).unlink()
        claim = claim_next_analysis_task()
        assert claim is not None

        execute_claimed_analysis_task(claim)

        run.refresh_from_db()
        self.assertEqual(run.status, AnalysisRun.Status.FAILED)
        self.assertEqual(run.error_code, "SNAPSHOT_INTEGRITY_UNAVAILABLE")
        self.assertNotIn(self.storage.name, run.safe_diagnostic)

    def test_queue_write_failure_rolls_back_the_run(self) -> None:
        with (
            patch(
                "allelefounder.analyses.services.AnalysisTask.objects.create",
                side_effect=DatabaseError("simulated queue unavailable"),
            ),
            self.assertRaises(DatabaseError),
        ):
            self._launch()

        self.assertFalse(AnalysisRun.objects.exists())

    def test_http_request_only_queues_work_and_tenant_isolation_is_complete(
        self,
    ) -> None:
        hidden = launch_analysis(
            organization=self.other_organization,
            resolved_plan=self.other_plan,
            actor=self.user,
            launch_token=uuid.uuid4(),
            simulation_scenario=AnalysisRun.SimulationScenario.SUCCESS,
        )[0]
        self._activate(self.user, self.organization)
        launch_page = self.client.get(
            reverse("analyses:launch", args=(self.plan.public_id,))
        )
        launch_token = launch_page.context["form"]["launch_token"].value()

        response = self.client.post(
            reverse("analyses:launch", args=(self.plan.public_id,)),
            {
                "launch_token": launch_token,
                "simulation_scenario": AnalysisRun.SimulationScenario.SUCCESS,
            },
        )
        run = AnalysisRun.objects.get(organization=self.organization)

        self.assertRedirects(
            response, reverse("analyses:detail", args=(run.public_id,))
        )
        self.assertEqual(run.status, AnalysisRun.Status.QUEUED)
        self.assertEqual(run.attempt_count, 0)
        listing = self.client.get(reverse("analyses:list"))
        hidden_detail = self.client.get(
            reverse("analyses:detail", args=(hidden.public_id,))
        )
        self.assertNotContains(listing, "HIDDEN-RUN")
        self.assertEqual(hidden_detail.status_code, 404)

    def test_reader_can_follow_but_cannot_launch_or_resume(self) -> None:
        run = self._launch(AnalysisRun.SimulationScenario.FAILURE)
        claim = claim_next_analysis_task()
        assert claim is not None
        execute_claimed_analysis_task(claim)
        self._activate(self.reader, self.organization)

        detail = self.client.get(reverse("analyses:detail", args=(run.public_id,)))
        launch = self.client.get(
            reverse("analyses:launch", args=(self.plan.public_id,))
        )
        resume = self.client.post(reverse("analyses:resume", args=(run.public_id,)))

        self.assertEqual(detail.status_code, 200)
        self.assertNotContains(detail, "Demander une reprise simulée")
        self.assertRedirects(
            launch, reverse("permission-denied"), target_status_code=403
        )
        self.assertRedirects(
            resume, reverse("permission-denied"), target_status_code=403
        )

    def test_empty_list_explains_that_launch_starts_from_a_snapshot(self) -> None:
        self._activate(self.user, self.organization)

        response = self.client.get(reverse("analyses:list"))

        self.assertContains(response, "Vous n’avez rien à saisir sur cette page")
        self.assertContains(response, reverse("snapshots:list"))
        self.assertNotContains(response, "Filtrer les analyses")


class ConcurrentAnalysisLaunchTests(TransactionTestCase):
    """Exerce le verrou PostgreSQL avec deux connexions réellement concurrentes."""

    def setUp(self) -> None:
        self.organization = Organization.objects.create(name="Laboratoire Concurrent")
        self.user = User.objects.create_user(
            "concurrent@example.test", "long-test-password-2026"
        )
        study = Study.objects.create(
            organization=self.organization,
            created_by=self.user,
            code="SYNTH-CONCURRENT",
            name="Lancements concurrents",
            assembly=Study.Assembly.GRCH38,
        )
        self.snapshot = StudySnapshot.objects.create(
            organization=self.organization,
            study=study,
            version=1,
            study_revision=study.revision,
            status=StudySnapshot.Status.APPROVED,
            validation_status=StudySnapshot.ValidationStatus.SIMULATED_VALID,
            review_digest="c" * 64,
            manifest_sha256="d" * 64,
            storage_prefix="snapshots/synthetic/concurrent",
            compiler_version="test",
            contract_version="test",
            created_by=self.user,
            approved_by=self.user,
            approved_at=timezone.now(),
        )
        self.plan = approved_synthetic_plan(
            organization=self.organization,
            snapshot=self.snapshot,
            actor=self.user,
            suffix="concurrent",
        )

    def test_two_simultaneous_requests_create_one_run(self) -> None:
        token = uuid.uuid4()
        barrier = threading.Barrier(2)
        results: list[tuple[int, bool]] = []
        errors: list[Exception] = []
        result_lock = threading.Lock()

        def launch_from_new_connection() -> None:
            close_old_connections()
            try:
                barrier.wait(timeout=5)
                run, created = launch_analysis(
                    organization=Organization.objects.get(pk=self.organization.pk),
                    resolved_plan=ResolvedAnalysisPlan.objects.get(pk=self.plan.pk),
                    actor=User.objects.get(pk=self.user.pk),
                    launch_token=token,
                    simulation_scenario=AnalysisRun.SimulationScenario.SUCCESS,
                )
                with result_lock:
                    results.append((run.pk, created))
            except Exception as error:
                with result_lock:
                    errors.append(error)
            finally:
                close_old_connections()

        threads = [
            threading.Thread(target=launch_from_new_connection) for _index in range(2)
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=10)

        self.assertFalse(errors)
        self.assertEqual(len(results), 2)
        self.assertEqual({pk for pk, _created in results}, {results[0][0]})
        self.assertEqual(sum(created for _pk, created in results), 1)
        self.assertEqual(AnalysisRun.objects.count(), 1)
        self.assertEqual(AnalysisTask.objects.count(), 1)
