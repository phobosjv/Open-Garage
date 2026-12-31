"""Cuanto le queda a cada disco: el de verdad y el falso pasan la misma suite (TEST-R005).

SYS-R004 y AC-201: medir no crea nada.
"""

from __future__ import annotations

import shutil
from collections.abc import Callable
from pathlib import Path

import pytest
from system_support import FakeDisks

from app.contexts.ops.adapters.disks import LocalDisks
from app.contexts.ops.ports.system import Disks
from app.shared.errors import ServiceUnavailableError

NewDisks = Callable[[list[Path]], Disks]


def _local(_places: list[Path]) -> Disks:
    return LocalDisks()


def _fake(places: list[Path]) -> Disks:
    """Los sitios que existen, en un mismo disco, como en una carpeta temporal."""
    disks = FakeDisks()
    for place in places:
        disks.put(place)
    return disks


@pytest.fixture(params=[_local, _fake], ids=["local", "fake"])
def new_disks(request: pytest.FixtureRequest) -> NewDisks:
    factory: NewDisks = request.param
    return factory


@pytest.fixture
def places(tmp_path: Path) -> list[Path]:
    found = [tmp_path / "datos", tmp_path / "ficheros"]
    for place in found:
        place.mkdir()
    return found


def test_a_place_has_its_free_and_total_bytes(new_disks: NewDisks, places: list[Path]) -> None:
    usage = new_disks(places).usage(places[0])

    assert 0 <= usage.free_bytes <= usage.total_bytes
    assert usage.total_bytes > 0


def test_two_places_on_one_disk_say_so(new_disks: NewDisks, places: list[Path]) -> None:
    """Para juntarlos (AC-103)."""
    disks = new_disks(places)

    assert disks.usage(places[0]).device == disks.usage(places[1]).device


def test_a_place_that_is_not_there_is_not_found_nor_created(
    new_disks: NewDisks, places: list[Path], tmp_path: Path
) -> None:
    """AC-201: sin el disco de las copias, la carpeta acabaria en otro disco."""
    missing = tmp_path / "copias"

    with pytest.raises(ServiceUnavailableError):
        new_disks(places).usage(missing)

    assert not missing.exists()


def test_local_disks_measure_what_the_system_says(tmp_path: Path) -> None:
    """Lo mismo que miran las subidas de documentos: lo libre para la aplicacion."""
    usage = LocalDisks().usage(tmp_path)

    assert usage.total_bytes == shutil.disk_usage(tmp_path).total
    assert usage.device == tmp_path.stat().st_dev
