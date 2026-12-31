"""Worker de procesamiento en segundo plano (ADR-0001, ADR-0004).

Proceso separado de la API (ARCH-R004). Toma trabajos de la tabla de cola con
concurrencia 1: en un equipo pequeno, dos OCR simultaneos no terminan antes, solo hacen
que la maquina responda peor a todo lo demas. Late en la base principal, desde un hilo
aparte, para que se sepa que esta en marcha (SYS-R003).
"""

from __future__ import annotations

import signal
import threading
from collections.abc import Callable
from types import FrameType

from app.config import get_settings
from app.container import Container
from app.contexts.jobs.ports.handlers import StopRequested
from app.platform.heartbeat import STOP_TIMEOUT_SECONDS, start_beating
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


def unless_restoring(
    run_next: Callable[[], bool], is_restoring: Callable[[], bool]
) -> Callable[[], bool]:
    """Mientras se restaura una copia no toma trabajos (OPS-R009). Lo mira antes de cada uno."""

    def run_next_unless_restoring() -> bool:
        return not is_restoring() and run_next()

    return run_next_unless_restoring


def stop_or_restoring(stop: threading.Event, is_restoring: Callable[[], bool]) -> StopRequested:
    """Restaurar es una orden de parar: el trabajo vuelve a la cola sin gastar intento."""

    def stop_requested() -> bool:
        return stop.is_set() or is_restoring()

    return stop_requested


def run_worker(container: Container) -> None:
    configure_logging(container.settings.log_level)
    stop = threading.Event()

    def request_stop(_signum: int, _frame: FrameType | None) -> None:
        stop.set()

    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)
    work(container, stop)


def work(container: Container, stop: threading.Event) -> None:
    """Latir y un trabajo tras otro, hasta que se pide parar."""
    log = get_logger("worker")
    is_restoring = container.maintenance.is_on
    runner = JobRunner(
        container.jobs_transaction,
        container.job_handlers,
        container.clock,
        stop_or_restoring(stop, is_restoring),
    )
    beating = start_beating(container.worker_beat, stop, log)
    log.info("worker_started", poll_interval=POLL_INTERVAL_SECONDS)
    keep_working(unless_restoring(runner.run_next, is_restoring), stop)
    beating.join(STOP_TIMEOUT_SECONDS)
    log.info("worker_stopped")


def main() -> None:
    run_worker(Container(get_settings()))


if __name__ == "__main__":
    main()
