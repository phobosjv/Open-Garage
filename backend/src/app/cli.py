"""Comandos del servidor, para lo que no se puede hacer desde la web.

    docker compose exec api python -m app.cli create-admin
    docker compose exec api python -m app.cli reset-admin-password
    docker compose exec api python -m app.cli grant-admin
    docker compose exec api python -m app.cli rebuild-search-index

Va junto a `main.py` porque tambien usa `container.py`, que conoce todos los contextos.
Dentro de uno de ellos romperia su aislamiento (ARCH-R002).
"""

from __future__ import annotations

import argparse
import sys
import warnings
from collections.abc import Sequence
from getpass import GetPassWarning, getpass

from app.config import get_settings
from app.container import Container
from app.contexts.identity.domain.password import MIN_LENGTH
from app.shared.errors import DomainError, ValidationError


class _NotConfirmedError(Exception):
    """Responder otra cosa que «sí» es cancelar."""


def main(arguments: Sequence[str] | None = None, container: Container | None = None) -> int:
    run = _parser().parse_args(arguments).run
    try:
        done = run(container or Container(get_settings()))
    except DomainError as error:
        reason = error.message
    except GetPassWarning:
        reason = "Hace falta un terminal: sin él, la contraseña se vería al escribirla"
    except UnicodeError:
        reason = "Hay un carácter que no se puede leer: comprueba que tu terminal usa UTF-8"
    except (EOFError, KeyboardInterrupt):
        reason = "\nCancelado"
    except _NotConfirmedError:
        reason = "Cancelado"
    else:
        print(done)
        return 0
    print(f"{reason}. No se ha guardado nada.", file=sys.stderr)
    return 1


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m app.cli", description="Comandos del servidor.")
    commands = parser.add_subparsers(required=True, metavar="comando")
    create = commands.add_parser("create-admin", help="crea un taller con su administrador")
    create.set_defaults(run=_create_admin)
    reset = commands.add_parser(
        "reset-admin-password", help="cambia la contraseña olvidada de un administrador"
    )
    reset.set_defaults(run=_reset_admin_password)
    grant = commands.add_parser(
        "grant-admin", help="hace administrador a un responsable, sin sacarlo de su taller"
    )
    grant.set_defaults(run=_grant_admin)
    rebuild = commands.add_parser(
        "rebuild-search-index", help="vuelve a crear el índice de búsqueda con lo que hay guardado"
    )
    rebuild.set_defaults(run=_rebuild_search_index)
    return parser


def _create_admin(container: Container) -> str:
    workshop_name = input("Nombre del taller: ")
    username = input("Usuario: ")
    account = container.admin_accounts.create(workshop_name, username, _ask_new_password())
    return f"Listo. Ya puedes entrar en la web como «{account.username}»."


def _reset_admin_password(container: Container) -> str:
    username = input("Usuario del administrador: ")
    container.admin_accounts.reset_password(username, _ask_new_password())
    return "Listo. La contraseña anterior ya no vale y se han cerrado sus sesiones."


def _grant_admin(container: Container) -> str:
    """No pide contrasena: conserva la suya, y funciona tambien sin terminal."""
    future = container.admin_accounts.future_admin(input("Usuario del responsable: "))
    print(
        f"La cuenta «{future.username}», del taller «{future.workshop_name}», pasará a ser "
        "de administrador. No hay orden para deshacerlo."
    )
    if input("Escribe «sí» para seguir: ").strip().lower() not in {"sí", "si"}:
        raise _NotConfirmedError
    container.admin_accounts.make_admin(future.username)
    return (
        f"Listo. «{future.username}» ya administra la instalación. Se han cerrado sus sesiones: "
        "al entrar otra vez verá «Administración»."
    )


def _rebuild_search_index(container: Container) -> str:
    container.searches.rebuild_index()
    return "Listo. El índice de búsqueda está al día."


def _ask_new_password() -> str:
    """No se admite como argumento: quedaria en el historial del terminal (SEC-R001)."""
    with warnings.catch_warnings():
        # Si no puede ocultarla, getpass solo avisa. Aqui es un error.
        warnings.simplefilter("error", GetPassWarning)
        password = getpass(f"Contraseña nueva, de {MIN_LENGTH} caracteres o más (no se verá): ")
        repeated = getpass("Repite la contraseña: ")
    if password != repeated:
        raise ValidationError("Las contraseñas no coinciden")
    return password


if __name__ == "__main__":
    raise SystemExit(main())
