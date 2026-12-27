"""Cuentas: nombre, contrasena temporal y quien puede gestionarlas."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from app.contexts.identity.domain.account import Account, normalize_username
from app.shared.errors import NotFoundError, PermissionDeniedError, ValidationError
from app.shared.principal import Principal, Role

NOW = datetime(2026, 12, 22, 10, 0, tzinfo=UTC)
ONE_WEEK = timedelta(days=7)
ONE_SECOND = timedelta(seconds=1)
NORTH, SOUTH = "taller-norte", "taller-sur"

Operation = Callable[[Account, Principal], Account]
OPERATIONS: dict[str, Operation] = {
    "deactivate": lambda target, actor: target.deactivated_by(actor),
    "reactivate": lambda target, actor: target.reactivated_by(actor),
    "reset": lambda target, actor: target.password_reset_by(actor, "hash-nuevo", NOW),
}
any_operation = pytest.mark.parametrize("operation", OPERATIONS.values(), ids=OPERATIONS)


def _actor(role: Role, workshop_id: str = NORTH) -> Principal:
    return Principal(account_id="quien-pide", workshop_id=workshop_id, role=role)


def _account(role: Role = Role.USER, workshop_id: str = NORTH, id: str = "destino") -> Account:
    return Account(
        id=id,
        workshop_id=workshop_id,
        username="lola",
        role=role,
        created_at=NOW,
        password_hash="hash-inventado",
    )


def _create(username: str = "lola", role: Role = Role.USER) -> Account:
    return Account.created_by(_actor(Role.OWNER), username, role, "hash-inventado", NOW)


def test_username_from_mobile_keyboard_is_normalized() -> None:
    """AC-102."""
    assert normalize_username(" Paco ") == "paco"


@pytest.mark.parametrize("username", ["abc", "a" * 32, "paco.garcia-2_x", " Paco "])
def test_valid_username_is_stored_normalized(username: str) -> None:
    assert _create(username).username == normalize_username(username)


@pytest.mark.parametrize(
    "username",
    ["", "  ", "ab", "a" * 33, "begoña", "maría", "dos palabras", "paco@norte", "pa\nco"],
)
def test_invalid_username_is_rejected(username: str) -> None:
    with pytest.raises(ValidationError) as rejected:
        _create(username)

    assert rejected.value.details == {"fields": ["username"]}


@pytest.mark.parametrize("creator", [Role.OWNER, Role.ADMIN])
@pytest.mark.parametrize("role", [Role.USER, Role.OWNER])
def test_new_account_belongs_to_the_workshop_of_its_creator(creator: Role, role: Role) -> None:
    """AC-006 y WKS-R002: no hay forma de indicar otro taller."""
    account = Account.created_by(_actor(creator, SOUTH), "lola", role, "hash-inventado", NOW)

    assert (account.workshop_id, account.role, account.is_active) == (SOUTH, role, True)


def test_user_cannot_create_accounts() -> None:
    """AC-203."""
    with pytest.raises(PermissionDeniedError):
        Account.created_by(_actor(Role.USER), "lola", Role.USER, "hash-inventado", NOW)


@pytest.mark.parametrize("creator", [Role.OWNER, Role.ADMIN])
def test_admin_role_cannot_be_assigned(creator: Role) -> None:
    """AC-208: un administrador solo nace con el comando del servidor."""
    with pytest.raises(ValidationError) as rejected:
        Account.created_by(_actor(creator), "lola", Role.ADMIN, "hash-inventado", NOW)

    assert rejected.value.details == {"fields": ["role"]}


@pytest.mark.parametrize(
    "account",
    [_create(), Account.first_owner(SOUTH, "marta", "hash-inventado", NOW)],
    ids=["created", "first_owner"],
)
def test_account_created_by_someone_else_has_a_temporary_password(account: Account) -> None:
    """IDN-R005 y AC-105: vale siete dias y ni un segundo mas."""
    assert account.must_change_password
    assert account.temporary_password_expires_at == NOW + ONE_WEEK
    assert account.can_log_in(NOW + ONE_WEEK - ONE_SECOND)
    assert not account.can_log_in(NOW + ONE_WEEK)


def test_first_owner_is_responsible_for_the_new_workshop() -> None:
    owner = Account.first_owner(SOUTH, "marta", "hash-inventado", NOW)

    assert (owner.workshop_id, owner.role) == (SOUTH, Role.OWNER)


def test_server_admin_has_a_definitive_password() -> None:
    """IDN-R004: el comando le ha pedido la contrasena a su titular."""
    admin = Account.server_admin(NORTH, "paco", "hash-inventado", NOW)

    assert admin.role is Role.ADMIN
    assert not admin.must_change_password
    assert admin.can_log_in(NOW + 10 * ONE_WEEK)


def test_owner_is_made_admin_in_the_same_workshop_with_the_same_password() -> None:
    """AC-010, IDN-R001 e IDN-R004."""
    owner = _account(Role.OWNER)

    assert owner.made_admin() == replace(owner, role=Role.ADMIN)


@pytest.mark.parametrize(
    ("account", "reason"),
    [
        (_account(Role.USER), "Solo se puede hacer administrador a un responsable"),
        (_account(Role.ADMIN), "Esa cuenta ya es de administrador"),
        (replace(_account(Role.OWNER), is_active=False), "Esa cuenta está desactivada"),
    ],
    ids=["user", "admin", "deactivated"],
)
def test_only_an_active_owner_can_be_made_admin(account: Account, reason: str) -> None:
    """AC-217."""
    with pytest.raises(ValidationError, match=reason):
        account.made_admin()


def test_own_password_replaces_the_temporary_one() -> None:
    """AC-005."""
    account = _create().with_own_password("hash-propio")

    assert account.password_hash == "hash-propio"
    assert not account.must_change_password
    assert account.can_log_in(NOW + 10 * ONE_WEEK)


def test_deactivated_account_cannot_log_in_and_recovers_as_it_was() -> None:
    """AC-106."""
    original = _account()

    deactivated = original.deactivated_by(_actor(Role.OWNER))

    assert not deactivated.can_log_in(NOW)
    assert deactivated.reactivated_by(_actor(Role.OWNER)) == original


def test_password_reset_replaces_the_password_with_a_temporary_one() -> None:
    """AC-008."""
    later = NOW + ONE_WEEK

    account = _account().password_reset_by(_actor(Role.OWNER), "hash-nuevo", later)

    assert account.password_hash == "hash-nuevo"
    assert account.temporary_password_expires_at == later + ONE_WEEK


@any_operation
@pytest.mark.parametrize("actor_role", [Role.OWNER, Role.ADMIN])
@pytest.mark.parametrize("target_role", [Role.USER, Role.OWNER])
def test_accounts_of_the_own_workshop_can_be_managed(
    operation: Operation, actor_role: Role, target_role: Role
) -> None:
    assert operation(_account(target_role), _actor(actor_role)).id == "destino"


@any_operation
@pytest.mark.parametrize("target_role", list(Role))
def test_owner_does_not_find_accounts_of_another_workshop(
    operation: Operation, target_role: Role
) -> None:
    """AC-204 y WKS-R004."""
    with pytest.raises(NotFoundError):
        operation(_account(target_role, SOUTH), _actor(Role.OWNER))


@any_operation
@pytest.mark.parametrize("target_role", [Role.USER, Role.ADMIN])
def test_admin_does_not_find_accounts_of_another_workshop(
    operation: Operation, target_role: Role
) -> None:
    """AC-209 y WKS-R005."""
    with pytest.raises(NotFoundError):
        operation(_account(target_role, SOUTH), _actor(Role.ADMIN))


def test_admin_only_reaches_other_owners_to_reset_their_password() -> None:
    """AC-008, AC-209 y ADR-0016: la unica excepcion al aislamiento."""
    owner, admin = _account(Role.OWNER, SOUTH), _actor(Role.ADMIN)

    assert owner.password_reset_by(admin, "hash-nuevo", NOW).must_change_password
    with pytest.raises(NotFoundError):
        owner.deactivated_by(admin)
    with pytest.raises(NotFoundError):
        owner.reactivated_by(admin)


@any_operation
@pytest.mark.parametrize("actor_role", [Role.OWNER, Role.ADMIN])
def test_admin_accounts_are_protected(operation: Operation, actor_role: Role) -> None:
    """AC-208 e IDN-R004."""
    with pytest.raises(PermissionDeniedError):
        operation(_account(Role.ADMIN), _actor(actor_role))


@any_operation
@pytest.mark.parametrize("role", [Role.OWNER, Role.ADMIN])
def test_own_account_is_protected(operation: Operation, role: Role) -> None:
    """AC-208: con una sesion ajena abierta no basta para quedarse con la cuenta."""
    actor = _actor(role)

    with pytest.raises(PermissionDeniedError):
        operation(_account(role, id=actor.account_id), actor)


@any_operation
@pytest.mark.parametrize("workshop_id", [NORTH, SOUTH])
def test_user_gets_the_same_refusal_for_any_account(operation: Operation, workshop_id: str) -> None:
    """AC-203: la respuesta tampoco revela si la cuenta es de otro taller."""
    with pytest.raises(PermissionDeniedError):
        operation(_account(workshop_id=workshop_id), _actor(Role.USER))


def test_password_hash_is_hidden_when_the_account_is_printed() -> None:
    """SEC-R001."""
    assert "hash-inventado" not in repr(_account())
