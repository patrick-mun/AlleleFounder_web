"""Consomme la file transactionnelle depuis un processus séparé du serveur web."""

from __future__ import annotations

import signal
import time
from typing import Any

from django.core.management.base import BaseCommand, CommandParser

from allelefounder.analyses.services import (
    claim_next_analysis_task,
    execute_claimed_analysis_task,
)


class Command(BaseCommand):
    """Exécute le worker simulé sans jamais appeler le moteur scientifique."""

    help = "Consomme les tâches d'analyse simulées."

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
            claim = claim_next_analysis_task()
            if claim is None:
                if options["once"] or (max_tasks and processed >= max_tasks):
                    break
                time.sleep(poll_interval)
                continue
            execute_claimed_analysis_task(claim)
            processed += 1
            if options["once"] or (max_tasks and processed >= max_tasks):
                break
        self.stdout.write(f"Tâches simulées traitées : {processed}")
