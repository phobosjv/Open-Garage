"""El worker y `copias` laten desde un hilo aparte, tambien mientras trabajan (SYS-R003).

AC-003, AC-004, AC-112 y AC-203. El reloj es simulado: ninguna prueba espera 3 minutos.
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterator
from datetime import datetime

import pytest
from identity_support import FakeClock
from jobs_support import UploadOne
from system_support import FakeLog, wait_until

from app.backup_service.main import serve
from app.container import Container
from app.contexts.jobs.domain.job import JobKind
from app.contexts.jobs.ports.handlers import JobStoppedError, StopRequested
from app.contexts.ops.domain.backup import Backup
from app.contexts.ops.domain.system import Service, ServiceState
from app.platform import heartbeat
from app.platform.heartbeat import start_beating
from app.shared.errors import ServiceUnavailableError
from app.shared.principal import Principal, Role
from app.worker.main import work

pytestmark = pytest.mark.usefixtures("no_initial_models")

ADMIN = Principal("cuenta-admin", "taller-admin", Role.ADMIN)


@pytest.fixture
def quick_beats(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(heartbeat, "BEAT_INTERVAL_SECONDS", 0.01)


@pytest.fixture
def stop() -> Iterator[threading.Event]:
    """Lo que quede latiendo al terminar una prueba, se para."""
    event = threading.Event()
    yield event
    event.set()


class Counting:
    """Late bien, o lanza cada error por orden."""

    def __init__(self, *errors: Exception) -> None:
        self.errors = list(errors)
        self.beats = 0

    def __call__(self) -> None:
        if self.errors:
            raise self.errors.pop(0)
        self.beats += 1


# --- El hilo


def test_it_beats_at_once_and_stops_when_asked(stop: threading.Event) -> None:
    """Al arrancar, sin esperar el primer minuto. Y la parada no espera al siguiente."""
    beat = Counting()

    beating = start_beating(beat, stop, FakeLog())
    wait_until(lambda: beat.beats == 1)
    stop.set()
    beating.join(5)

    assert not beating.is_alive()
    assert beat.beats == 1


@pytest.mark.usefixtures("quick_beats")
def test_it_beats_every_interval(stop: threading.Event) -> None:
    beat = Counting()

    start_beating(beat, stop, FakeLog())

    wait_until(lambda: beat.beats >= 3)


@pytest.mark.usefixtures("quick_beats")
def test_a_beat_that_fails_does_not_stop_the_next(stop: threading.Event) -> None:
    """AC-203: la base ocupada se anota sin mas; lo inesperado, con su detalle."""
    beat = Counting(ServiceUnavailableError("ocupada"), RuntimeError("inesperado"))
    log = FakeLog()

    start_beating(beat, stop, log)

    wait_until(lambda: beat.beats >= 1)
    assert log.events == [("warning", "heartbeat_failed"), ("exception", "heartbeat_error")]


# --- El worker


class LongJob:
    """Un documento que tarda: no termina hasta que se pide parar."""

    def __init__(self) -> None:
        self.started = threading.Event()

    def run(self, document_id: str, stop_requested: StopRequested) -> None:
        self.started.set()
        while not stop_requested():
            threading.Event().wait(0.005)
        raise JobStoppedError


def state_of(container: Container, service: Service) -> ServiceState:
    report = container.system_status.check(ADMIN)
    return next(each.state for each in report.services if each.service is service)


def follows_the_clock(
    container: Container, service: Service, clock: FakeClock
) -> Callable[[], bool]:
    return lambda: container.heartbeats[service].last_beat(service) == clock.now


@pytest.mark.usefixtures("quick_beats")
def test_the_worker_beats_while_it_prepares_a_long_document(
    app_container: Container, upload_one: UploadOne, clock: FakeClock, stop: threading.Event
) -> None:
    """AC-003: diez minutos con el mismo documento, y sigue en marcha."""
    upload_one("manual-largo.pdf")
    job = LongJob()
    app_container.job_handlers = {JobKind.PREPARE_DOCUMENT: job}
    worker = threading.Thread(target=work, args=(app_container, stop))
    worker.start()

    assert job.started.wait(10)
    for _ in range(10):
        clock.advance(minutes=1)
        wait_until(follows_the_clock(app_container, Service.WORKER, clock))
    assert state_of(app_container, Service.WORKER) is ServiceState.RUNNING

    stop.set()
    worker.join(10)
    assert not worker.is_alive()


def test_the_worker_does_not_beat_while_restoring(app_container: Container) -> None:
    """AC-112: la base se esta cambiando. `copias`, en cambio, si."""
    worker = app_container.heartbeats[Service.WORKER]
    app_container.maintenance.turn_on()

    assert app_container.worker_beat() is False
    assert app_container.copias_beat() is True
    assert worker.last_beat(Service.WORKER) is None

    app_container.maintenance.turn_off()
    assert app_container.worker_beat() is True
    assert worker.last_beat(Service.WORKER) is not None


# --- `copias`


class LongBackup:
    """Una copia que tarda hasta que se la suelta."""

    def __init__(self) -> None:
        self.started = threading.Event()
        self.release = threading.Event()

    def run_if_due(self, now: datetime) -> Backup | None:
        self.started.set()
        self.release.wait(10)
        return None


@pytest.mark.usefixtures("quick_beats")
def test_copias_beats_while_it_makes_a_long_backup(
    app_container: Container, clock: FakeClock, stop: threading.Event
) -> None:
    """AC-004."""
    backup = LongBackup()
    app_container.daily_backups = backup
    service = threading.Thread(target=serve, args=(app_container, stop))
    service.start()

    try:
        assert backup.started.wait(10)
        for _ in range(10):
            clock.advance(minutes=1)
            wait_until(follows_the_clock(app_container, Service.COPIAS, clock))
        assert state_of(app_container, Service.COPIAS) is ServiceState.RUNNING
    finally:
        stop.set()
        backup.release.set()
    service.join(10)
    assert not service.is_alive()
