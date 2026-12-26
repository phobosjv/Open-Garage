"""El servicio `copias` (ADR-0024).

Proceso propio, como el worker (ARCH-R004): hace la copia diaria a su hora y rota despues.
Cada minuto mira si toca. De un fallo solo deja el motivo en el registro (OPS-R012).
"""

from __future__ import annotations

import signal
import threading
from types import FrameType

from structlog.stdlib import BoundLogger

from app.config import get_settings
from app.container import Container
from app.contexts.ops.domain.backup import BackupFailedError
from app.platform.logging import configure_logging, get_logger

POLL_INTERVAL_SECONDS = 60


def run_once(container: Container, log: BoundLogger) -> None:
    try:
        backup = container.daily_backups.run_if_due(container.clock())
    except BackupFailedError as failure:
        log.warning("backup_failed", reason=failure.reason.value)
    except Exception:
        log.exception("backup_error")
    else:
        if backup is not None:
            log.info("backup_done", backup=backup.id)


def start(container: Container, log: BoundLogger) -> None:
    """Lo que dejo a medias un corte, fuera; y las que sobren, tambien."""
    try:
        container.backup_store.discard_unfinished()
        container.rotate_backups.run(container.clock())
    except BackupFailedError as failure:
        log.warning("backup_cleanup_failed", reason=failure.reason.value)
    except Exception:
        log.exception("backup_cleanup_error")


def run_service(container: Container) -> None:
    settings = container.settings
    configure_logging(settings.log_level)
    log = get_logger("backups")
    stop = threading.Event()

    def request_stop(_signum: int, _frame: FrameType | None) -> None:
        stop.set()

    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)

    start(container, log)
    log.info("backups_started", hour=settings.backup_hour, zone=settings.tz)
    while not stop.is_set():
        run_once(container, log)
        # Esperar en el evento, y no con sleep, hace que la parada sea inmediata.
        stop.wait(POLL_INTERVAL_SECONDS)
    log.info("backups_stopped")


def main() -> None:
    run_service(Container(get_settings()))


if __name__ == "__main__":
    main()
