"""Worker de procesamiento en segundo plano (ADR-0001, ADR-0004).

Proceso separado de la API (ARCH-R004). Toma trabajos de la tabla de cola con
concurrencia 1: en un equipo pequeno, dos OCR simultaneos no terminan antes, solo hacen
que la maquina responda peor a todo lo demas.
"""

from __future__ import annotations

import signal
import threading
from collections.abc import Callable
from types import FrameType

from app.config import get_settings
from app.container import Container
from app.platform.logging import configure_logging, get_logger
from app.worker.runner import JobRunner

POLL_INTERVAL_SECONDS = 5


def keep_working(run_next: Callable[[], bool], stop: threading.Event) -> None:
    """Un trabajo tras otro. Solo espera cuando no hay ninguno o algo ha fallado."""
    log = get_logger("worker")
    while not stop.is_set():
        try:
            did_something = run_next()
        except Exception:
            # La base de datos ocupada, por ejemplo. Si quedo uno a medias, se recupera despues.
            log.exception("worker_error")
            did_something = False
        if not did_something:
            # Esperar en el evento, y no con sleep, hace que la parada sea inmediata.
            stop.wait(POLL_INTERVAL_SECONDS)


def run_worker(container: Container) -> None:
    configure_logging(container.settings.log_level)
    log = get_logger("worker")
    stop = threading.Event()

    def request_stop(_signum: int, _frame: FrameType | None) -> None:
        stop.set()

    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)

    runner = JobRunner(
        container.jobs_transaction, container.job_handlers, container.clock, stop.is_set
    )
    log.info("worker_started", poll_interval=POLL_INTERVAL_SECONDS)
    keep_working(runner.run_next, stop)
    log.info("worker_stopped")


def main() -> None:
    run_worker(Container(get_settings()))


if __name__ == "__main__":
    main()
