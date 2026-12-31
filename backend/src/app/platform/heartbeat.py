"""El latido de un servicio, desde un hilo aparte (SYS-R003, ADR-0028).

Late tambien mientras el servicio prepara un manual de media hora o hace una copia: si latiera su
bucle, pareceria parado justo cuando mas trabaja.
"""

from __future__ import annotations

import threading
from collections.abc import Callable

from structlog.stdlib import BoundLogger

from app.shared.errors import ServiceUnavailableError

BEAT_INTERVAL_SECONDS = 60
# Al parar, lo que se espera a un latido a medias: con la base ocupada, hasta 10 segundos. Uno
# colgado mas tiempo no retrasa la parada.
STOP_TIMEOUT_SECONDS = 15


def start_beating(
    beat: Callable[[], object], stop: threading.Event, log: BoundLogger
) -> threading.Thread:
    """Late al arrancar y cada minuto, hasta que se pide parar.

    Un latido que falla, por ejemplo con la base ocupada, se anota y se espera al siguiente: nunca
    para el servicio.
    """

    def keep_beating() -> None:
        while not stop.is_set():
            try:
                beat()
            except ServiceUnavailableError:
                log.warning("heartbeat_failed")
            except Exception:
                log.exception("heartbeat_error")
            # Esperar en el evento, y no con sleep, hace que la parada sea inmediata.
            stop.wait(BEAT_INTERVAL_SECONDS)

    # De fondo: si algo se queda colgado al latir, no impide que el servicio se cierre.
    thread = threading.Thread(target=keep_beating, name="latido", daemon=True)
    thread.start()
    return thread
