"""Los nombres que da cada contexto al registro de administracion (SYS-R008, ARCH-R002).

Los talleres de `identity`, las categorias de `taxonomy` y los modelos de `vehicles`, con el
nombre de ahora. Lo que no existe no sale.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest
from identity_support import PASSWORD
from vehicles_support import a_model, add

from app.container import Container
from app.contexts.identity.adapters.repositories import SqlWorkshopNames
from app.contexts.identity.domain.account import Account
from app.contexts.taxonomy.adapters.repositories import SqlCategoryNames
from app.contexts.vehicles.adapters.other_contexts import SqlModelTitles
from app.shared.principal import Principal, Role

pytestmark = pytest.mark.usefixtures("no_initial_models")


def test_workshops_by_their_name_now(app_container: Container, ana: Account) -> None:
    admin = Principal(ana.id, ana.workshop_id, Role.ADMIN)
    south, _ = app_container.workshops.create(admin, "Taller Sur", "pepe")
    app_container.workshops.change(admin, south.id, "Taller del Sur", None)

    with app_container.session_factory() as db:
        found = SqlWorkshopNames(db).of([south.id, ana.workshop_id, "no-existe"])

    assert found == {south.id: "Taller del Sur", ana.workshop_id: "Taller Norte"}


def test_each_admin_with_their_workshop(
    app_container: Container, ana: Account, paco: Account
) -> None:
    """Solo las cuentas `admin`: para saber si restablecen en su taller o en otro."""
    other = app_container.admin_accounts.create("Taller Este", "eva", PASSWORD)

    with app_container.session_factory() as db:
        found = SqlWorkshopNames(db).admin_workshops()

    assert found == {ana.id: ana.workshop_id, other.id: other.workshop_id}


def test_categories_by_their_name_now(app_container: Container, ana: Account) -> None:
    admin = Principal(ana.id, ana.workshop_id, Role.ADMIN)
    upholstery = app_container.categories.create(admin, "Tapicería", None)
    app_container.categories.change(admin, upholstery.id, "Tapicería y asientos", None)

    with app_container.session_factory() as db:
        found = SqlCategoryNames(db).of([upholstery.id, "no-existe"])

    assert found == {upholstery.id: "Tapicería y asientos"}


@pytest.mark.parametrize(
    ("years", "title"),
    [
        ({"year_from": 1999, "year_to": 2002}, "SEAT Ibiza, 1999 a 2002"),
        ({"year_from": 2001, "year_to": 2001}, "SEAT Ibiza, 2001"),
        ({"year_from": 2017, "year_to": None}, "SEAT Ibiza, desde 2017"),
    ],
    ids=["range", "one_year", "still_made"],
)
def test_models_as_in_the_list_of_models(
    app_container: Container, years: dict[str, int | None], title: str
) -> None:
    """Como `modelTitle` de la web."""
    model = a_model(**years)
    add(app_container.vehicles_transaction, model)

    with app_container.session_factory() as db:
        found = SqlModelTitles(db).of([model.id, "no-existe"])

    assert found == {model.id: title}


@pytest.mark.parametrize(
    "names_of",
    [
        lambda db: SqlWorkshopNames(db).of,
        lambda db: SqlCategoryNames(db).of,
        lambda db: SqlModelTitles(db).of,
    ],
    ids=["workshops", "categories", "models"],
)
def test_nothing_asked_nothing_found(
    app_container: Container, names_of: Callable[..., Callable[[list[str]], object]]
) -> None:
    with app_container.session_factory() as db:
        assert names_of(db)([]) == {}
