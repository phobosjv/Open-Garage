"""Worker de procesamiento en segundo plano (ADR-0001, ADR-0004).

Proceso separado de la API (ARCH-R004). Toma trabajos de la tabla de cola con
concurrencia 1: en un equipo pequeno, dos OCR simultaneos no terminan antes, solo hacen
que la maquina responda peor a todo lo demas.
"""

from __future__ import annotations

import signal
import threading
from types import FrameType

from app.config import get_settings
from app.platform.logging import configure_logging, get_logger

POLL_INTERVAL_SECONDS = 5


def main() -> None:
    configure_logging(get_settings().log_level)
    log = get_logger("worker")
    stop = threading.Event()

    def request_stop(_signum: int, _frame: FrameType | None) -> None:
        stop.set()

    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)

    log.info("worker_started", poll_interval=POLL_INTERVAL_SECONDS)
    # E6 anade aqui la toma atomica de un trabajo pendiente. Esperar en el evento, y
    # no con sleep, hace que la parada sea inmediata.
    while not stop.wait(POLL_INTERVAL_SECONDS):
        pass
    log.info("worker_stopped")


if __name__ == "__main__":
    main()
