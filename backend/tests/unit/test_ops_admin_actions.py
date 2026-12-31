"""El registro de administracion, sin base de datos (TEST-R003, system_spec.md)."""

from __future__ import annotations

from collections.abc import Collection, Iterator, Mapping
from contextlib import contextmanager
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import pytest

from app.contexts.ops.application.admin_actions import AdminActionLog, ListedAction
from app.contexts.ops.domain.admin_actions import (
    ACCOUNT_RESET,
    SHOWN,
    LoggedAction,
    destination_name,
)
from app.shared.errors import PermissionDeniedError
from app.shared.pagination import Page, PagedResult
from app.shared.principal import Principal, Role

NOW = datetime(2026, 12, 31, 15, 31, 30, tzinfo=UTC)
MADRID = ZoneInfo("Europe/Madrid")
ADMIN = Principal("cuenta-ana", "taller-norte", Role.ADMIN)


def logged(action: str, target_id: str, actor: str | None = "cuenta-ana") -> LoggedAction:
    return LoggedAction(f"id-{action}", action, target_id, actor, None, NOW)


class FakeNames:
    def __init__(self, names: Mapping[str, str]) -> None:
        self.names = names
        self.asked: list[set[str]] = []

    def of(self, ids: Collection[str]) -> Mapping[str, str]:
        self.asked.append(set(ids))
        return {each: self.names[each] for each in ids if each in self.names}


class FakeWorkshops(FakeNames):
    def admin_workshops(self) -> Mapping[str, str]:
        return {"cuenta-ana": "taller-norte"}


class FakeActions:
    def __init__(self, found: list[LoggedAction]) -> None:
        self.found = found
        self.asked: list[tuple[set[str], Mapping[str, str], Page]] = []

    def page(
        self, actions: Collection[str], admin_workshops: Mapping[str, str], page: Page
    ) -> PagedResult[LoggedAction]:
        self.asked.append((set(actions), admin_workshops, page))
        return PagedResult(self.found, total=45)


class FakeStore:
    def __init__(self, found: list[LoggedAction]) -> None:
        self.actions = FakeActions(found)
        self.workshops = FakeWorkshops({"taller-sur": "Taller Sur"})
        self.accounts = FakeNames({"cuenta-ana": "ana", "cuenta-paco": "paco"})
        self.categories = FakeNames({"cat-frenos": "Frenos"})
        self.models = FakeNames({"modelo-ibiza": "SEAT Ibiza, 1999 a 2002"})


def log_of(store: FakeStore) -> AdminActionLog:
    @contextmanager
    def read() -> Iterator[FakeStore]:
        yield store

    return AdminActionLog(read, MADRID)


def listed(*found: LoggedAction) -> list[ListedAction]:
    return list(log_of(FakeStore(list(found))).page(ADMIN, Page()).items)


def described(found: LoggedAction) -> tuple[str | None, str | None, bool]:
    (each,) = listed(found)
    return each.actor, each.target, each.target_gone


# --- La lista cerrada


def test_only_the_closed_list_is_asked_for() -> None:
    """SYS-R008: ni lo de los documentos, ni las cuentas creadas, ni los modelos creados."""
    store = FakeStore([])

    found = log_of(store).page(ADMIN, Page(20, 40))

    assert found.total == 45
    actions, admins, page = store.actions.asked[0]
    assert actions == set(SHOWN)
    assert admins == {"cuenta-ana": "taller-norte"}
    assert page == Page(20, 40)
    assert {"account.created", "vehicle_model.created", "document.deleted"}.isdisjoint(actions)
    assert ACCOUNT_RESET in actions


@pytest.mark.parametrize("role", [Role.OWNER, Role.USER])
def test_only_the_admin_reads_it(role: Role) -> None:
    """SYS-R001."""
    with pytest.raises(PermissionDeniedError):
        log_of(FakeStore([])).page(Principal("cuenta", "taller", role), Page())


# --- Quien y sobre que


def test_who_did_it_by_their_username() -> None:
    assert described(logged("jobs.retried", "failed"))[0] == "ana"


def test_the_server_did_it() -> None:
    """AC-108."""
    assert described(logged("account.made_admin", "cuenta-paco", actor=None)) == (
        None,
        "paco",
        False,
    )


@pytest.mark.parametrize(
    ("found", "target"),
    [
        (logged("workshop.renamed", "taller-sur"), "Taller Sur"),
        (logged(ACCOUNT_RESET, "cuenta-paco"), "paco"),
        (logged("category.renamed", "cat-frenos"), "Frenos"),
        (logged("vehicle_model.updated", "modelo-ibiza"), "SEAT Ibiza, 1999 a 2002"),
    ],
    ids=["workshop", "account", "category", "model"],
)
def test_what_it_was_about_by_its_name_now(found: LoggedAction, target: str) -> None:
    """AC-107."""
    assert described(found) == ("ana", target, False)


@pytest.mark.parametrize(
    "found",
    [
        logged("workshop.created", "taller-que-no-esta"),
        logged("category.created", "cat-borrada"),
        logged("vehicle_model.updated", "modelo-borrado"),
    ],
    ids=["workshop", "category", "model"],
)
def test_what_is_no_longer_there_says_so(found: LoggedAction) -> None:
    """AC-107."""
    assert described(found) == ("ana", None, True)


@pytest.mark.parametrize("action", ["category.deleted", "vehicle_model.deleted"])
def test_deletions_are_not_looked_up(action: str) -> None:
    """La accion ya dice que se borro."""
    store = FakeStore([logged(action, "cat-frenos")])

    (each,) = log_of(store).page(ADMIN, Page()).items

    assert (each.target, each.target_gone) == (None, True)
    assert store.categories.asked == [] and store.models.asked == []


def test_a_backup_by_its_date_on_the_server_clock_even_if_gone() -> None:
    """A las 02:00 en UTC son las 03:00 en Madrid en invierno."""
    assert described(logged("backup.restored", "20261231T020000Z-diaria")) == (
        "ana",
        "2026-12-31 03:00",
        False,
    )


def test_a_backup_name_that_cannot_be_read_names_nothing() -> None:
    assert described(logged("backup.exported", "no-es-una-copia")) == ("ana", None, False)


@pytest.mark.parametrize(
    ("target_id", "target"),
    [("s3:s3.example.com", "s3: s3.example.com"), ("sin-destino", None)],
)
def test_a_destination_by_its_kind_and_server(target_id: str, target: str | None) -> None:
    found = logged("backup.destination_disconnected", target_id)

    assert described(found) == ("ana", target, False)


@pytest.mark.parametrize(
    "action",
    ["installation.renamed", "document_settings.changed", "jobs.retried"],
)
def test_actions_about_nothing_name_nothing(action: str) -> None:
    assert described(logged(action, "installation")) == ("ana", None, False)


def test_names_are_asked_for_once_per_page() -> None:
    """Todos los de la pagina de una vez, y no una consulta por linea."""
    store = FakeStore(
        [
            logged("workshop.created", "taller-sur"),
            logged("workshop.renamed", "taller-sur"),
            logged(ACCOUNT_RESET, "cuenta-paco", actor=None),
        ]
    )

    log_of(store).page(ADMIN, Page())

    assert store.workshops.asked == [{"taller-sur"}]
    assert store.accounts.asked == [{"cuenta-paco", "cuenta-ana"}]
    assert store.categories.asked == [] and store.models.asked == []


def test_the_id_and_moment_come_as_they_were_logged() -> None:
    found = logged("jobs.retried", "failed")

    (each,) = listed(found)

    assert each.logged == found


# --- El destino


def test_destination_name() -> None:
    assert destination_name("sftp:192.0.2.10") == "sftp: 192.0.2.10"
    assert destination_name("sin-destino") is None
