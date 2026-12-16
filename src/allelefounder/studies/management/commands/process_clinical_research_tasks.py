"""Consomme la file documentaire depuis un processus isolé du serveur web."""

from __future__ import annotations

import signal
import time
from typing import Any

from django.core.management.base import BaseCommand, CommandParser

from allelefounder.studies.clinical_research import (
    claim_next_clinical_research_task,
    execute_claimed_clinical_research_task,
)


class Command(BaseCommand):
    """Exécute les recherches publiques et brouillons documentaires."""

    help = "Consomme les tâches de recherche clinique documentaire."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--once", action="store_true")
        parser.add_argument("--max-tasks", type=int, default=0)
        parser.add_argument("--poll-interval", type=float, default=2.0)

    def handle(self, *args: Any, **options: Any) -> None:
        poll_interval = max(0.1, min(float(options["poll_interval"]), 30.0))
        max_tasks = max(0, int(options["max_tasks"]))
        stop_requested = False

        def request_stop(_signum: int, _frame: object) -> None:
            nonlocal stop_requested
            stop_requested = True

        signal.signal(signal.SIGTERM, request_stop)
        signal.signal(signal.SIGINT, request_stop)
        processed = 0
        while not stop_requested:
            claim = claim_next_clinical_research_task()
            if claim is None:
                if options["once"] or (max_tasks and processed >= max_tasks):
                    break
                time.sleep(poll_interval)
                continue
            execute_claimed_clinical_research_task(claim)
            processed += 1
            if options["once"] or (max_tasks and processed >= max_tasks):
                break
        self.stdout.write(f"Tâches documentaires traitées : {processed}")
