"""El registro de administracion, solo para leerlo (SYS-R008, SYS-R009).

Quien lo hizo y sobre que, con el nombre de ahora. Nada de dentro de un taller (SYS-R002).
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import tzinfo

from app.contexts.ops.application.panel import label
from app.contexts.ops.domain.admin_actions import (
    DELETIONS,
    SHOWN,
    LoggedAction,
    Subject,
    destination_name,
)
from app.contexts.ops.domain.backup import Backup, NotABackupIdError
from app.contexts.ops.ports.admin_actions import AdminLogReading, AdminLogStore
from app.shared.pagination import Page, PagedResult
from app.shared.principal import Principal, Role

# Los que tienen un nombre que se busca: lo demas se nombra solo, o no se nombra.
_LOOKED_UP = (Subject.WORKSHOP, Subject.ACCOUNT, Subject.CATEGORY, Subject.MODEL)

# Un nombre por cada identificador que existe.
Lookup = Callable[[Collection[str]], Mapping[str, str]]


@dataclass(frozen=True)
class ListedAction:
    logged: LoggedAction
    actor: str | None  # su usuario; None, el servidor
    target: str | None
    target_gone: bool  # lo que nombraba ya no existe


class AdminActionLog:
    def __init__(self, read: AdminLogReading, zone: tzinfo) -> None:
        self._read = read
        self._zone = zone

    def page(self, actor: Principal, page: Page) -> PagedResult[ListedAction]:
        """Solo el `admin` (SYS-R001). Mirarlo no anota nada."""
        actor.require_role(Role.ADMIN)
        with self._read() as store:
            found = store.actions.page(SHOWN.keys(), store.workshops.admin_workshops(), page)
            names = _names(store, found.items)
        return PagedResult([self._listed(each, names) for each in found.items], found.total)

    def _listed(
        self, logged: LoggedAction, names: Mapping[Subject, Mapping[str, str]]
    ) -> ListedAction:
        actor_id = logged.actor_account_id
        actor = None if actor_id is None else names[Subject.ACCOUNT].get(actor_id)
        target, gone = self._target(logged, names)
        return ListedAction(logged, actor, target, gone)

    def _target(
        self, logged: LoggedAction, names: Mapping[Subject, Mapping[str, str]]
    ) -> tuple[str | None, bool]:
        subject = SHOWN[logged.action]
        if subject is Subject.BACKUP:
            # Aunque ya no exista: su fecha va en su nombre.
            return self._backup(logged.target_id), False
        if subject is Subject.DESTINATION:
            return destination_name(logged.target_id), False
        if subject is Subject.NOTHING:
            return None, False
        if logged.action in DELETIONS:
            return None, True
        name = names[subject].get(logged.target_id)
        return name, name is None

    def _backup(self, backup_id: str) -> str | None:
        try:
            return label(Backup.from_id(backup_id), self._zone)
        except NotABackupIdError:
            return None


def _names(
    store: AdminLogStore, found: Sequence[LoggedAction]
) -> Mapping[Subject, Mapping[str, str]]:
    """Todos los de la pagina de una vez, y no uno por linea."""
    wanted: dict[Subject, set[str]] = {subject: set() for subject in _LOOKED_UP}
    for each in found:
        subject = SHOWN[each.action]
        if subject in wanted and each.action not in DELETIONS:
            wanted[subject].add(each.target_id)
        if each.actor_account_id is not None:
            wanted[Subject.ACCOUNT].add(each.actor_account_id)
    lookups: Mapping[Subject, Lookup] = {
        Subject.WORKSHOP: store.workshops.of,
        Subject.ACCOUNT: store.accounts.of,
        Subject.CATEGORY: store.categories.of,
        Subject.MODEL: store.models.of,
    }
    return {subject: lookups[subject](ids) if ids else {} for subject, ids in wanted.items()}
