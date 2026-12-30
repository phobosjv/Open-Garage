"""El destino por HTTP: conectarlo, cambiarlo, desconectarlo y subir a el (ADR-0025,
ops_contracts.md).

AC-009, AC-010 y AC-012 en lo que toca a la API, AC-202 y AC-301. Probarlo y subir lo hace
`copias`: aqui se ve el encargo.
"""

from __future__ import annotations

import base64
import json
from collections.abc import Callable
from pathlib import Path

import pytest
import sqlalchemy as sa
from documents_support import Json, assert_refused
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.config import Settings
from app.container import Container
from app.contexts.identity.domain.account import Account
from app.contexts.ops.adapters.destination_files import CURRENT_NAME, NEW_NAME
from app.contexts.ops.domain.backup import FailureReason
from app.contexts.ops.domain.destination import Destination, DestinationKind, RemotePlace
from app.contexts.ops.domain.request import BackupRequest, RequestKind

pytestmark = pytest.mark.usefixtures("no_initial_models")

KEY = "una clave inventada para las pruebas, larga"
SECRET = "secreto-de-prueba"
DESTINATION = "/api/v1/backup-destination"
STATUS = "/api/v1/backup-status"
S3: Json = {
    "kind": "s3",
    "endpoint": "https://s3.example.com",
    "region": "",
    "bucket": "copias-del-taller",
    "access_key_id": "clave-de-prueba",
    "secret_access_key": SECRET,
}
# Una clave inventada: su tipo delante, como en las de verdad, y ceros.
_KEY_BLOB = base64.b64encode(b"\x00\x00\x00\x0bssh-ed25519" + bytes(36)).decode()
SFTP: Json = {
    "kind": "sftp",
    "host": "192.0.2.10",
    "user": "taller",
    "password": "contraseña de prueba",
    "folder": "",
    "host_key": f"192.0.2.10 ssh-ed25519 {_KEY_BLOB}",
}

SignIn = Callable[..., TestClient]


@pytest.fixture
def settings(settings: Settings) -> Settings:
    return settings.model_copy(update={"backup_encryption_key": SecretStr(KEY)})


@pytest.fixture
def admin(signed_in: SignIn, ana: Account) -> TestClient:
    return signed_in(ana.username)


@pytest.fixture
def lola(signed_in: SignIn, add_account: Callable[..., Account], paco: Account) -> TestClient:
    """Una cuenta `user` del taller de Paco."""
    add_account(paco.workshop_id, "lola")
    return signed_in("lola")


@pytest.fixture
def secrets(app_container: Container) -> Path:
    return app_container.settings.secrets_path


@pytest.fixture
def keyless(app_container: Container) -> None:
    """Antes de crear la aplicacion: sin clave en el servidor."""
    update = {"backup_encryption_key": None}
    app_container.settings = app_container.settings.model_copy(update=update)


def audited(container: Container) -> list[tuple[str, str, str | None]]:
    query = sa.text(
        "SELECT action, target_id, actor_account_id FROM audit_log"
        " WHERE action LIKE 'backup.%' ORDER BY rowid"
    )
    with container.session_factory() as session:
        return [(row[0], row[1], row[2]) for row in session.execute(query)]


def connected_requests(container: Container) -> list[BackupRequest]:
    return [r for r in container.ops_state.open_requests() if r.kind is RequestKind.CONNECT]


@pytest.mark.parametrize("method", ["put", "delete"])
@pytest.mark.parametrize("who", ["owner", "lola"])
def test_only_the_admin(request: pytest.FixtureRequest, who: str, method: str) -> None:
    """AC-301: sus datos de acceso dan las copias de todos los talleres."""
    browser: TestClient = request.getfixturevalue(who)
    assert_refused(browser.request(method, DESTINATION, json=S3), 403)


@pytest.mark.parametrize("body", [S3, SFTP])
def test_the_admin_asks_to_connect_and_copias_gets_it_to_test(
    admin: TestClient, app_container: Container, secrets: Path, body: Json
) -> None:
    """AC-009: los datos quedan para probarlos. Hasta que van, no hay destino."""
    response = admin.put(DESTINATION, json=body)

    assert response.status_code == 202
    assert (response.json()["kind"], response.json()["status"]) == ("connect", "pending")
    assert [r.id for r in connected_requests(app_container)] == [response.json()["id"]]
    saved = json.loads((secrets / NEW_NAME).read_text(encoding="utf-8"))
    assert (saved["kind"], saved.get("bucket"), saved.get("port")) == (
        body["kind"],
        body.get("bucket"),
        None if body["kind"] == "s3" else 22,
    )
    assert not (secrets / CURRENT_NAME).exists()
    assert admin.get(STATUS).json()["destination"]["connected"] is False
    assert SECRET not in response.text


def test_a_wrong_field_is_marked_and_what_was_written_is_not_repeated(
    admin: TestClient, app_container: Container, secrets: Path
) -> None:
    """Puede ser un secreto. Y no se guarda nada."""
    response = admin.put(DESTINATION, json={**S3, "secret_access_key": f"{SECRET} con espacios"})

    assert_refused(response, 422, fields=["body.secret_access_key"])
    assert SECRET not in response.text
    assert not secrets.exists()
    assert connected_requests(app_container) == []


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"password": "contraseña de prueba"}, "body.password"),
        ({"nombre": "otro"}, "body.nombre"),
        ({"kind": "drive"}, "body.kind"),
        ({"bucket": "b" * 129}, "body.bucket"),
        ({"secret_access_key": SECRET * 40}, "body.secret_access_key"),
    ],
)
def test_what_is_not_of_its_kind_or_is_too_long_is_refused(
    admin: TestClient, secrets: Path, change: Json, field: str
) -> None:
    response = admin.put(DESTINATION, json={**S3, **change})

    assert_refused(response, 422, fields=[field])
    assert SECRET not in response.text
    assert not secrets.exists()


@pytest.mark.parametrize("port", [True, "23", 22.5])
def test_a_port_is_a_number_as_it_is(admin: TestClient, port: object) -> None:
    """Sin convertirlo: `true` no es el puerto 1."""
    assert_refused(admin.put(DESTINATION, json={**SFTP, "port": port}), 422, fields=["body.port"])


@pytest.mark.usefixtures("keyless")
def test_without_the_key_there_is_nothing_to_upload(admin: TestClient, secrets: Path) -> None:
    """OPS-R005: lo que sale del servidor va cifrado."""
    response = admin.put(DESTINATION, json=S3)

    assert_refused(response, 409)
    assert response.json()["error"]["message"] == "Falta la clave de cifrado en el servidor"
    assert not secrets.exists()


def test_one_destination_is_tested_at_a_time(
    admin: TestClient, app_container: Container, secrets: Path
) -> None:
    """El que se esta probando no se cambia por otro a medias."""
    admin.put(DESTINATION, json=S3)

    response = admin.put(DESTINATION, json=SFTP)

    assert_refused(response, 409)
    assert "otro destino" in response.json()["error"]["message"]
    assert json.loads((secrets / NEW_NAME).read_text(encoding="utf-8"))["kind"] == "s3"
    assert len(connected_requests(app_container)) == 1


def test_the_status_says_where_the_destination_is(
    admin: TestClient, app_container: Container
) -> None:
    """Donde esta y como le fue, nunca sus datos de acceso."""
    place = RemotePlace(DestinationKind.SFTP, "192.0.2.10", "copias")
    app_container.ops_state.save_destination(
        Destination(
            place=place,
            key_fingerprint="f" * 64,
            last_failure_reason=FailureReason.REMOTE_HOST_CHANGED,
        )
    )

    destination = admin.get(STATUS).json()["destination"]

    assert destination == {
        "connected": True,
        "kind": "sftp",
        "host": "192.0.2.10",
        "path": "copias",
        "folder": "open-garage-exportaciones",
        "last_upload_at": None,
        "last_failure_at": None,
        "last_failure_reason": "remote_host_changed",
        "remote_backups": [],
    }


def test_the_admin_disconnects_it(
    admin: TestClient, app_container: Container, ana: Account, secrets: Path
) -> None:
    """AC-012: se borran sus datos de acceso. En el destino no se borra nada."""
    place = RemotePlace(DestinationKind.S3, "s3.example.com", "copias-del-taller")
    app_container.ops_state.save_destination(Destination.connected_to(place, "f" * 64))
    secrets.mkdir()
    (secrets / CURRENT_NAME).write_text("{}", encoding="utf-8")
    (secrets / NEW_NAME).write_text("{}", encoding="utf-8")

    response = admin.delete(DESTINATION)

    assert response.status_code == 204
    assert admin.get(STATUS).json()["destination"]["connected"] is False
    assert list(secrets.iterdir()) == []
    assert audited(app_container) == [
        ("backup.destination_disconnected", "s3:s3.example.com", ana.id)
    ]


def test_disconnecting_with_nothing_connected_is_recorded_too(
    admin: TestClient, app_container: Container, ana: Account
) -> None:
    assert admin.delete(DESTINATION).status_code == 204
    assert audited(app_container) == [("backup.destination_disconnected", "sin-destino", ana.id)]


@pytest.mark.parametrize("method", ["put", "delete"])
def test_a_backup_disk_that_is_not_there(
    admin: TestClient, app_container: Container, secrets: Path, method: str
) -> None:
    """AC-202: sin la carpeta de las copias no hay donde dejar el encargo ni el estado."""
    app_container.settings.backup_target_path.write_text("no es una carpeta")

    response = admin.request(method, DESTINATION, json=S3)

    assert response.status_code == 503
    error = response.json()["error"]
    assert (error["code"], error["details"]) == (
        "service_unavailable",
        {"reason": "target_unavailable"},
    )
    assert not secrets.exists()


UPLOADS = "/api/v1/backup-uploads"


def connect(container: Container) -> None:
    place = RemotePlace(DestinationKind.S3, "s3.example.com", "copias-del-taller")
    container.ops_state.save_destination(Destination.connected_to(place, "f" * 64))


@pytest.mark.parametrize("who", ["owner", "lola"])
def test_only_the_admin_uploads(request: pytest.FixtureRequest, who: str) -> None:
    browser: TestClient = request.getfixturevalue(who)
    assert_refused(browser.post(UPLOADS), 403)


def test_the_admin_asks_to_upload_now(
    admin: TestClient, app_container: Container, ana: Account
) -> None:
    """«Subir ahora»: lo sube `copias` en su turno (OPS-R010)."""
    connect(app_container)

    response = admin.post(UPLOADS)

    assert response.status_code == 202
    body = response.json()
    assert (body["kind"], body["status"], body["backup_id"]) == ("upload", "pending", None)
    (waiting,) = app_container.ops_state.open_requests()
    assert (waiting.id, waiting.kind, waiting.requested_by) == (
        body["id"],
        RequestKind.UPLOAD,
        ana.id,
    )


def test_without_a_destination_there_is_nowhere_to_upload(
    admin: TestClient, app_container: Container
) -> None:
    response = admin.post(UPLOADS)

    assert_refused(response, 409)
    assert response.json()["error"]["message"] == "No hay ningún destino conectado"
    assert app_container.ops_state.open_requests() == []


@pytest.mark.usefixtures("keyless")
def test_without_the_key_nothing_is_uploaded(admin: TestClient, app_container: Container) -> None:
    """OPS-R005: lo que sale del servidor va cifrado."""
    connect(app_container)

    response = admin.post(UPLOADS)

    assert_refused(response, 409)
    assert response.json()["error"]["message"] == "Falta la clave de cifrado en el servidor"
    assert app_container.ops_state.open_requests() == []


def test_uploading_without_the_backup_disk(admin: TestClient, app_container: Container) -> None:
    """AC-202: sin la carpeta de las copias no hay donde dejar el encargo."""
    app_container.settings.backup_target_path.write_text("no es una carpeta")

    response = admin.post(UPLOADS)

    assert response.status_code == 503
    assert response.json()["error"]["details"] == {"reason": "target_unavailable"}


THEIRS = "20261201T020000Z-diaria"
PLACE = RemotePlace(DestinationKind.S3, "s3.example.com", "copias-del-taller")


def fetches(backup_id: str) -> str:
    return f"/api/v1/remote-backups/{backup_id}/fetches"


def seen_there(container: Container, fingerprint: str | None, *backup_ids: str) -> None:
    """Un destino conectado, subido con esa clave, y lo que se vio alli."""
    assert fingerprint is not None
    container.ops_state.save_destination(Destination.connected_to(PLACE, fingerprint))
    container.ops_state.record_remote_backups(PLACE, backup_ids)


@pytest.mark.parametrize("who", ["owner", "lola"])
def test_only_the_admin_fetches(request: pytest.FixtureRequest, who: str) -> None:
    browser: TestClient = request.getfixturevalue(who)
    assert_refused(browser.post(fetches(THEIRS)), 403)


def test_the_admin_asks_to_bring_a_copy_from_there(
    admin: TestClient, app_container: Container, ana: Account
) -> None:
    """AC-011: la trae `copias` en su turno (OPS-R010), con el nombre que tiene alli."""
    seen_there(app_container, app_container.backup_key_fingerprint, THEIRS)

    response = admin.post(fetches(THEIRS))

    assert response.status_code == 202
    body = response.json()
    assert (body["kind"], body["status"], body["backup_id"]) == ("fetch", "pending", THEIRS)
    (waiting,) = app_container.ops_state.open_requests()
    assert (waiting.id, waiting.kind, waiting.requested_by) == (body["id"], "fetch", ana.id)


@pytest.mark.parametrize(
    ("key", "backup_id"),
    [(None, "20261202T020000Z-diaria"), (None, "no-es-una-copia"), ("e" * 64, THEIRS)],
)
def test_a_copy_not_seen_there_with_this_key_is_not_found(
    admin: TestClient, app_container: Container, key: str | None, backup_id: str
) -> None:
    """AC-111: lo que se vio alli con otra clave no se abre con la de ahora."""
    seen_there(app_container, key or app_container.backup_key_fingerprint, THEIRS)

    response = admin.post(fetches(backup_id))

    assert_refused(response, 404)
    assert response.json()["error"]["message"] == "Esa copia no está en el destino"
    assert app_container.ops_state.open_requests() == []


def test_without_a_destination_nothing_is_fetched(
    admin: TestClient, app_container: Container
) -> None:
    response = admin.post(fetches(THEIRS))

    assert_refused(response, 409)
    assert response.json()["error"]["message"] == "No hay ningún destino conectado"


@pytest.mark.usefixtures("keyless")
def test_without_the_key_nothing_is_fetched(admin: TestClient, app_container: Container) -> None:
    seen_there(app_container, "f" * 64, THEIRS)

    response = admin.post(fetches(THEIRS))

    assert_refused(response, 409)
    assert response.json()["error"]["message"] == "Falta la clave de cifrado en el servidor"
    assert app_container.ops_state.open_requests() == []
