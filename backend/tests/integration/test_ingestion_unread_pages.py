"""Volver a leer las paginas que no se pudieron leer (ING-R009). Los programas son simulados."""

from __future__ import annotations

from collections.abc import Callable

import pytest
from documents_support import Json, Saved, uploaded, url
from fastapi.testclient import TestClient
from identity_support import FakeClock
from ingestion_support import (
    NATIVE,
    SCANNED,
    Programs,
    a_worker,
    fails,
    pages,
    preparation,
    work,
)

from app.config import Settings
from app.container import Container
from app.contexts.identity.domain.account import Account
from app.shared.programs import ProgramFailedError, ProgramFailure

NO_MEMORY = fails(ProgramFailedError(ProgramFailure.MEMORY))


@pytest.fixture
def settings(settings: Settings) -> Settings:
    return settings.model_copy(update={"ocr_enabled": True})


@pytest.fixture
def programs(app_container: Container) -> Programs:
    return Programs(app_container)


@pytest.fixture
def finish(app_container: Container, clock: FakeClock) -> Callable[[], int]:
    return lambda: work(a_worker(app_container, clock))


@pytest.fixture
def incomplete(
    owner: TestClient, category: str, programs: Programs, finish: Callable[[], int]
) -> Json:
    """Con una pagina de texto, y tres escaneadas: una en blanco y dos que no se han podido leer."""
    programs.pdf.texts = {b"manual": [NATIVE, SCANNED, SCANNED, SCANNED]}
    programs.ocr.blank = {"página 2"}
    programs.ocr.on_page = {"página 3": NO_MEMORY, "página 4": NO_MEMORY}
    document = uploaded(owner, category, "manual")
    assert finish() == 2
    assert preparation(owner, document)["is_partial"] is True
    programs.ocr.on_page = {}
    programs.ocr.read.clear()
    return document


def retry(browser: TestClient, document: Json) -> Json:
    answer = browser.post(url(document, "/retries"))
    assert answer.status_code == 200, answer.text
    result: Json = answer.json()["preparation"]
    return result


def test_only_unread_pages_are_read_again(
    app_container: Container,
    signed_in: Callable[..., TestClient],
    add_account: Callable[..., Account],
    owner: TestClient,
    paco: Account,
    programs: Programs,
    finish: Callable[[], int],
    incomplete: Json,
) -> None:
    """AC-117: ni las que traen texto ni la que esta en blanco. Lo pide cualquiera del taller."""
    before = pages(app_container, incomplete)
    add_account(paco.workshop_id, "lola")

    told = retry(signed_in("lola"), incomplete)

    assert (told["state"], told["has_text"], told["is_partial"]) == ("pending", True, False)
    assert pages(app_container, incomplete) == [*before[:2], (3, "", None), (4, "", None)]

    assert finish() == 1

    assert programs.ocr.read == ["página 3", "página 4"]
    assert pages(app_container, incomplete) == [
        *before[:2],
        (3, "Leído: página 3", "ocr"),
        (4, "Leído: página 4", "ocr"),
    ]
    told = preparation(owner, incomplete)
    assert (told["state"], told["is_partial"]) == ("ready", False)


def test_page_that_fails_again_is_still_missing(
    owner: TestClient, programs: Programs, finish: Callable[[], int], incomplete: Json
) -> None:
    """Y se puede volver a pedir, las veces que haga falta."""
    programs.ocr.on_page = {"página 4": NO_MEMORY}

    for expected in (["página 3"], []):
        programs.ocr.read.clear()
        assert retry(owner, incomplete)["state"] == "pending"
        assert finish() == 1
        assert programs.ocr.read == expected
        assert preparation(owner, incomplete)["is_partial"] is True


def test_retrying_a_complete_document_changes_nothing(
    owner: TestClient, finish: Callable[[], int], incomplete: Json, saved: Saved
) -> None:
    """AC-211: la pagina en blanco no cuenta como sin leer."""
    retry(owner, incomplete)
    finish()
    before = saved()

    assert retry(owner, incomplete)["state"] == "ready"

    assert saved() == before
    assert finish() == 0


def test_what_a_limit_left_out_is_still_missing(
    owner: TestClient,
    category: str,
    programs: Programs,
    finish: Callable[[], int],
    saved: Saved,
) -> None:
    """AC-117: tambien con todas sus paginas leidas. Y por si solo no hace trabajar a nadie."""
    programs.pdf.texts, programs.pdf.has_more = {b"largo": [SCANNED]}, True
    programs.ocr.on_page = {"página 1": NO_MEMORY}
    document = uploaded(owner, category, "largo")
    finish()
    programs.ocr.on_page = {}

    retry(owner, document)
    assert finish() == 1

    told = preparation(owner, document)
    assert (told["state"], told["has_text"], told["is_partial"]) == ("ready", True, True)
    before = saved()
    assert retry(owner, document)["state"] == "ready"
    assert saved() == before


def test_retrying_while_it_is_read_changes_nothing(
    owner: TestClient, programs: Programs, finish: Callable[[], int], incomplete: Json, saved: Saved
) -> None:
    """La que acaba de fallar volveria a entrar en la misma tanda, una y otra vez."""
    retry(owner, incomplete)
    seen = []

    def retry_now() -> None:
        before = saved()
        retry(owner, incomplete)
        seen.append(saved() == before)

    programs.ocr.on_page = {"página 3": NO_MEMORY, "página 4": retry_now}

    assert finish() == 1

    assert seen == [True]
    assert programs.ocr.read == ["página 4"]


def test_workshops_do_not_reach_each_others_unread_pages(
    app_container: Container, ana: Account, paco: Account, incomplete: Json, saved: Saved
) -> None:
    """TEST-R010 y AC-212."""
    document_id, before = str(incomplete["id"]), saved()

    with app_container.documents_transaction() as store:
        assert not store.preparations.forget_unreadable(ana.workshop_id, document_id)
        assert not store.preparations.forget_unreadable(paco.workshop_id, "no-existe")

    assert saved() == before
