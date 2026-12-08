"""Port de scan antimalware, simulé explicitement en développement."""

from __future__ import annotations

from enum import StrEnum
from typing import Protocol

from django.conf import settings

from .storage import StorageReceipt


class ScanResult(StrEnum):
    SIMULATED_CLEAN = "SIMULATED_CLEAN"
    FAILED = "FAILED"


class EvidenceScanner(Protocol):
    def scan(self, receipt: StorageReceipt) -> ScanResult: ...


class SimulatedEvidenceScanner:
    """Adaptateur local réservé aux données synthétiques de développement."""

    def scan(self, receipt: StorageReceipt) -> ScanResult:
        del receipt
        return ScanResult.SIMULATED_CLEAN


class UnavailableEvidenceScanner:
    """Refuse l'acceptation lorsque le contrôle technique n'est pas configuré."""

    def scan(self, receipt: StorageReceipt) -> ScanResult:
        del receipt
        return ScanResult.FAILED


def get_evidence_scanner() -> EvidenceScanner:
    if settings.EVIDENCE_SCANNER_MODE == "simulated-clean":
        return SimulatedEvidenceScanner()
    return UnavailableEvidenceScanner()
