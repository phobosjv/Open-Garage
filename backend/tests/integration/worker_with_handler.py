"""El worker de verdad, en su propio proceso, con un procesador de prueba.

python worker_with_handler.py endless|quick
"""

from __future__ import annotations

import sys
import time

from app.config import get_settings
from app.container import Container
from app.contexts.jobs.domain.job import JobKind
from app.contexts.jobs.ports.handlers import JobStoppedError, StopRequested
from app.worker.main import run_worker


class Endless:
    """No termina hasta que se lo piden."""

    def run(self, document_id: str, stop_requested: StopRequested) -> None:
        while not stop_requested():
            time.sleep(0.01)
        raise JobStoppedError


class Quick:
    def run(self, document_id: str, stop_requested: StopRequested) -> None:
        return


if __name__ == "__main__":
    container = Container(get_settings())
    handler = Endless() if sys.argv[1] == "endless" else Quick()
    container.job_handlers = {JobKind.PREPARE_DOCUMENT: handler}
    run_worker(container)
