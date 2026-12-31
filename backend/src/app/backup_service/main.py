"""El servicio `copias` (ADR-0024).

Proceso propio, como el worker (ARCH-R004): hace la copia diaria a su hora, rota despues, la
sube al destino y atiende los encargos de la web, de uno en uno (OPS-R010). De un fallo solo
deja el motivo en el registro (OPS-R012). Late en `estado.db`, desde un hilo aparte, para que se
sepa que esta en marcha (SYS-R003).
"""

from __future__ import annotations

import signal
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from types import FrameType

from structlog.stdlib import BoundLogger

from app.config import MIN_BACKUP_KEY_LENGTH, Settings, get_settings
from app.container import Container
from app.contexts.ops.domain.backup import BackupFailedError
from app.contexts.ops.domain.request import BackupRequest, RequestKind
from app.platform.heartbeat import STOP_TIMEOUT_SECONDS, start_beating
from app.platform.logging import configure_logging, get_logger

# Lo mismo que tarda la pantalla en volver a preguntar.
POLL_INTERVAL_SECONDS = 5


@contextmanager
def _logged(log: BoundLogger, failed: str, error: str) -> Iterator[None]:
    """Un fallo no para el servicio. Uno previsto deja su motivo; uno inesperado, su detalle."""
    try:
        yield
    except BackupFailedError as failure:
        log.warning(failed, reason=failure.reason.value)
    except Exception:
        log.exception(error)


def run_once(container: Container, log: BoundLogger) -> None:
    """La diaria si toca, la exportacion caducada fuera, la subida si toca, y el siguiente
    encargo."""
    with _logged(log, "backup_failed", "backup_error"):
        backup = container.daily_backups.run_if_due(container.clock())
        if backup is not None:
            log.info("backup_done", backup=backup.id)
    with _logged(log, "export_cleanup_failed", "export_cleanup_error"):
        if container.export_backup.discard_expired():
            log.info("export_expired")
    with _logged(log, "requests_unavailable", "upload_queue_error"):
        # Tras la diaria: asi la copia nueva sube en esta misma vuelta.
        container.upload_backups.queue_if_due(container.clock())
    with _logged(log, "requests_unavailable", "request_error"):
        request = container.serve_requests.run_next()
        if request is not None:
            _log_finished(log, request)


def _log_finished(log: BoundLogger, request: BackupRequest) -> None:
    if request.reason is None:
        log.info("request_done", kind=request.kind.value, backup=request.backup_id)
    else:
        log.warning("request_failed", kind=request.kind.value, reason=request.reason.value)


def start(container: Container, log: BoundLogger) -> None:
    """Lo que dejo a medias un corte, fuera; lo cortado, fallido, o terminado si era restaurar; y
    las que sobren, tambien fuera.

    Se rota despues de recuperar: la copia que se estaba restaurando puede ser de las que sobran.
    """
    cleaned = False
    with _logged(log, "backup_cleanup_failed", "backup_cleanup_error"):
        container.backup_store.discard_unfinished()
        cleaned = True
    with _logged(log, "requests_unavailable", "request_error"):
        for request in container.serve_requests.recover():
            if request.kind is RequestKind.RESTORE:
                _log_finished(log, request)
            else:
                log.warning("request_interrupted", kind=request.kind.value)
    with _logged(log, "import_cleanup_failed", "import_cleanup_error"):
        # Despues de recuperar: un fichero cuyo encargo se corto ya no lo importa nadie.
        container.import_backup.clean_inbox()
    if container.maintenance.is_on():
        # Solo queda puesto si no se pudo volver a la copia previa: lo quita quien administra.
        log.error("maintenance_left_on")
    if cleaned:
        with _logged(log, "backup_cleanup_failed", "backup_cleanup_error"):
            container.rotate_backups.run(container.clock())


def check_key(settings: Settings) -> None:
    """Una clave corta es un descuido al instalar: mejor no arrancar que exportar sin ella.

    Vacia es no tenerla: la copia del servidor se hace igual (OPS-R005).
    """
    key = settings.backup_encryption_key
    if key is not None and key.get_secret_value() and not settings.has_backup_key:
        raise SystemExit(
            "Configuracion no valida. Revisa el fichero .env:\n"
            f"  - BACKUP_ENCRYPTION_KEY: debe tener al menos {MIN_BACKUP_KEY_LENGTH} caracteres"
        )


def run_service(container: Container) -> None:
    settings = container.settings
    check_key(settings)
    configure_logging(settings.log_level)
    stop = threading.Event()

    def request_stop(_signum: int, _frame: FrameType | None) -> None:
        stop.set()

    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)
    serve(container, stop)


def serve(container: Container, stop: threading.Event) -> None:
    """Latir y atender, hasta que se pide parar.

    Late antes de recuperar: terminar una restauracion cortada puede llevar un buen rato.
    """
    settings = container.settings
    log = get_logger("backups")
    beating = start_beating(container.copias_beat, stop, log)
    start(container, log)
    log.info("backups_started", hour=settings.backup_hour, zone=settings.tz)
    while not stop.is_set():
        run_once(container, log)
        # Esperar en el evento, y no con sleep, hace que la parada sea inmediata.
        stop.wait(POLL_INTERVAL_SECONDS)
    beating.join(STOP_TIMEOUT_SECONDS)
    log.info("backups_stopped")


def main() -> None:
    run_service(Container(get_settings()))


if __name__ == "__main__":
    main()
