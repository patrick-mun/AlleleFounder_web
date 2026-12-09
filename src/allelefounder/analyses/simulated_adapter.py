"""Adaptateur déterministe du lot 6, sans import ni commande scientifique."""

from __future__ import annotations

from dataclasses import dataclass

from .models import AnalysisRun

SIMULATED_STAGES = (
    ("snapshot-integrity", "Contrôler l’intégrité de l’instantané"),
    ("contract-validation", "Valider le contrat d’entrée simulé"),
    ("pipeline-simulation", "Exécuter le pipeline simulé"),
    ("manifest-publication", "Publier le manifest simulé"),
)


@dataclass(frozen=True)
class SimulatedInterruption:
    """Issue synthétique stable injectée à une étape précise."""

    stage_id: str
    run_status: str
    step_status: str
    error_code: str
    safe_diagnostic: str


def interruption_for(
    run: AnalysisRun, attempt_number: int
) -> SimulatedInterruption | None:
    """Retourne l'issue prévue ; une reprise réussit toujours au second essai."""
    if attempt_number > 1:
        return None
    outcomes = {
        AnalysisRun.SimulationScenario.FAILURE: SimulatedInterruption(
            stage_id="pipeline-simulation",
            run_status=AnalysisRun.Status.FAILED,
            step_status="FAILED",
            error_code="SIMULATED_ENGINE_FAILURE",
            safe_diagnostic=(
                "Le moteur factice a signalé un échec technique. La reprise "
                "simulée est autorisée."
            ),
        ),
        AnalysisRun.SimulationScenario.BLOCKED: SimulatedInterruption(
            stage_id="contract-validation",
            run_status=AnalysisRun.Status.BLOCKED,
            step_status="BLOCKED",
            error_code="SIMULATED_CONTRACT_BLOCK",
            safe_diagnostic=(
                "Une porte contractuelle simulée bloque ce run. Aucune conclusion "
                "scientifique n’est produite."
            ),
        ),
        AnalysisRun.SimulationScenario.TIMEOUT: SimulatedInterruption(
            stage_id="pipeline-simulation",
            run_status=AnalysisRun.Status.FAILED,
            step_status="FAILED",
            error_code="SIMULATED_TIMEOUT",
            safe_diagnostic=(
                "Le délai du worker simulé a été dépassé. La reprise est autorisée."
            ),
        ),
    }
    return outcomes.get(run.simulation_scenario)
