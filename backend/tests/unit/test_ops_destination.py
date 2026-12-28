"""El destino de las copias: sus datos, comprobados, y lo que se sabe de el (ADR-0025, AC-010)."""

from __future__ import annotations

import base64
from datetime import UTC, datetime
from typing import Any

import pytest

from app.contexts.ops.domain.destination import (
    FOLDER,
    Destination,
    DestinationKind,
    RemotePlace,
    S3Settings,
    SftpSettings,
    key_fingerprint,
    key_folder,
    remote_settings,
)
from app.shared.errors import ValidationError

SECRET = "s3cr3t-de-prueba"
PASSWORD = "una contraseña de prueba"


def _key(key_type: str, body: bytes = bytes(36)) -> str:
    """Una clave inventada: su tipo delante, como en las de verdad, y ceros."""
    named = key_type.encode()
    return base64.b64encode(len(named).to_bytes(4, "big") + named + body).decode()


ED25519 = _key("ssh-ed25519")
HOST_KEY = f"copias.example.net ssh-ed25519 {ED25519}"


def _s3(**changes: Any) -> dict[str, Any]:
    values = {
        "endpoint": "https://s3.example.com",
        "region": "",
        "bucket": "copias-del-taller",
        "access_key_id": "clave-de-prueba",
        "secret_access_key": SECRET,
    }
    return {**values, **changes}


def _sftp(**changes: Any) -> dict[str, Any]:
    values = {
        "host": "copias.example.net",
        "port": None,
        "user": "taller",
        "password": PASSWORD,
        "folder": "open-garage",
        "host_key": HOST_KEY,
    }
    return {**values, **changes}


def _rejected(kind: str, values: dict[str, Any]) -> ValidationError:
    with pytest.raises(ValidationError) as caught:
        remote_settings(kind, values)
    return caught.value


def _fields(kind: str, values: dict[str, Any]) -> list[str]:
    return list(_rejected(kind, values).details["fields"])


def test_an_s3_destination_keeps_what_was_written_without_spaces_at_the_ends() -> None:
    settings = remote_settings("s3", _s3(bucket=" copias-del-taller ", region="eu-central-003"))

    assert settings == S3Settings(
        endpoint="https://s3.example.com",
        region="eu-central-003",
        bucket="copias-del-taller",
        access_key_id="clave-de-prueba",
        secret_access_key=SECRET,
    )
    assert settings.place == RemotePlace(DestinationKind.S3, "s3.example.com", "copias-del-taller")


def test_the_settings_never_show_their_secrets() -> None:
    """Si algun dia se registran, no van en el registro (SEC-R015)."""
    s3 = remote_settings("s3", _s3())
    sftp = remote_settings("sftp", _sftp())

    assert SECRET not in repr(s3)
    assert "clave-de-prueba" not in repr(s3)
    assert PASSWORD not in repr(sftp)


@pytest.mark.parametrize(
    ("written", "kept"),
    [
        ("https://s3.example.com/", "https://s3.example.com"),
        ("https://s3.example.com:9000", "https://s3.example.com:9000"),
        ("https://192.0.2.10", "https://192.0.2.10"),
        ("https://[2001:db8::1]:9000", "https://[2001:db8::1]:9000"),
    ],
)
def test_an_endpoint_is_the_server_and_its_port(written: str, kept: str) -> None:
    settings = remote_settings("s3", _s3(endpoint=written))

    assert isinstance(settings, S3Settings)
    assert settings.endpoint == kept


@pytest.mark.parametrize(
    "endpoint",
    [
        "",
        "s3.example.com",
        "http://s3.example.com",
        "https://",
        "https://s3.example.com/copias",
        "https://usuario@s3.example.com",
        "https://s3.example.com?a=1",
        "https://s3.example.com#a",
        "https://s3.example.com:",
        "https://s3.example.com:0",
        "https://s3.example.com:99999",
        "https://s3.example.com:puerto",
        "https://[2001:db8::1",
        "https://-s3.example.com",
        "https://s3.example.com\n",
        "https://s3.example.com/\t",
        f"https://{'a' * 250}.com",
    ],
)
def test_an_endpoint_with_anything_else_is_rejected(endpoint: str) -> None:
    error = _rejected("s3", _s3(endpoint=endpoint))

    assert error.details == {"fields": ["endpoint"]}
    assert error.message.startswith("La dirección empieza por https://")


@pytest.mark.parametrize("region", ["EU", "eu central", "eu_central", "a" * 33, "eu\n"])
def test_a_region_is_lowercase_letters_digits_and_hyphens(region: str) -> None:
    assert _fields("s3", _s3(region=region)) == ["region"]


@pytest.mark.parametrize("bucket", ["ab", "-copias", "copias-", "Copias", "mis copias", "a" * 64])
def test_a_bucket_follows_the_s3_naming_rules(bucket: str) -> None:
    assert _fields("s3", _s3(bucket=bucket)) == ["bucket"]


@pytest.mark.parametrize("key", ["", "   ", "con espacio", "a" * 257, "clave\n"])
def test_access_keys_have_no_spaces(key: str) -> None:
    assert _fields("s3", _s3(access_key_id=key, secret_access_key=key)) == [
        "access_key_id",
        "secret_access_key",
    ]


def test_one_wrong_field_says_why_and_never_repeats_what_was_written() -> None:
    """Lo escrito puede ser un secreto."""
    written = f"{SECRET} con espacios"
    error = _rejected("s3", _s3(secret_access_key=written))

    assert error.details == {"fields": ["secret_access_key"]}
    assert error.message == "Escribe el secreto de la clave, sin espacios"
    assert SECRET not in str(error)


def test_several_wrong_fields_are_all_marked() -> None:
    error = _rejected("s3", _s3(endpoint="http://s3.example.com", bucket="X"))

    assert error.details == {"fields": ["endpoint", "bucket"]}
    assert error.message == "Hay datos que no valen. Revisa los marcados"


def test_a_field_of_the_other_kind_is_rejected() -> None:
    """Los que no se mandan, o van vacios de verdad (None), no cuentan."""
    error = _rejected("s3", _s3(password=PASSWORD, host="copias.example.net", port=None))

    assert error.details == {"fields": ["host", "password"]}
    assert PASSWORD not in str(error)
    assert _fields("sftp", _sftp(bucket="copias-del-taller")) == ["bucket"]


def test_a_missing_field_counts_as_empty() -> None:
    """La region puede ir vacia. La carpeta tambien, y el puerto es el 22."""
    assert _fields("s3", {}) == ["endpoint", "bucket", "access_key_id", "secret_access_key"]
    assert _fields("sftp", {}) == ["host", "user", "password", "host_key"]


@pytest.mark.parametrize("kind", ["", "S3", "drive", "ftp"])
def test_only_s3_and_sftp(kind: str) -> None:
    error = _rejected(kind, {})

    assert error.details == {"fields": ["kind"]}
    assert error.message == "Elige S3 o SFTP"


def test_a_value_that_is_not_text_is_rejected() -> None:
    error = _rejected("s3", _s3(bucket=3))

    assert error.details == {"fields": ["bucket"]}
    assert error.message == "Aquí va un texto"


def test_an_sftp_destination_uses_port_22_unless_told() -> None:
    settings = remote_settings("sftp", _sftp())

    assert settings == SftpSettings(
        host="copias.example.net",
        port=22,
        user="taller",
        password=PASSWORD,
        folder="open-garage",
        host_key=HOST_KEY,
    )
    assert settings.place == RemotePlace(DestinationKind.SFTP, "copias.example.net", "open-garage")


def test_a_password_is_kept_as_written() -> None:
    """Un espacio en los extremos puede ser parte de ella."""
    settings = remote_settings("sftp", _sftp(password=f" {PASSWORD} "))

    assert isinstance(settings, SftpSettings)
    assert settings.password == f" {PASSWORD} "


@pytest.mark.parametrize("password", ["", "a" * 257, "con\nsalto", "con\ttabulador"])
def test_a_password_has_no_control_characters(password: str) -> None:
    assert _fields("sftp", _sftp(password=password)) == ["password"]


@pytest.mark.parametrize("host", ["192.0.2.10", "2001:db8::1", "Copias.Example.NET", "nas"])
def test_a_host_is_a_name_or_an_ip(host: str) -> None:
    line = f"{host.lower()} ssh-ed25519 {ED25519}"
    settings = remote_settings("sftp", _sftp(host=host, host_key=line))

    assert isinstance(settings, SftpSettings)
    assert settings.host == host


@pytest.mark.parametrize(
    "host", ["", "taller@copias.example.net", "copias.example.net:23", "dos nombres", "-nas", "a_b"]
)
def test_a_host_has_no_user_port_or_spaces(host: str) -> None:
    """Solo se marca el servidor: la huella no se puede mirar contra uno que no vale."""
    assert _fields("sftp", _sftp(host=host)) == ["host"]


@pytest.mark.parametrize("port", [0, 65536, -1, True, "22"])
def test_a_port_is_a_number_from_1_to_65535(port: object) -> None:
    """Solo se marca el puerto: la huella no se puede mirar contra uno que no vale."""
    assert _fields("sftp", _sftp(port=port)) == ["port"]


@pytest.mark.parametrize("user", ["", "dos palabras", "a" * 129, "taller\n"])
def test_a_user_has_no_spaces(user: str) -> None:
    assert _fields("sftp", _sftp(user=user)) == ["user"]


@pytest.mark.parametrize(
    ("written", "kept"),
    [("", ""), ("open-garage/", "open-garage"), ("copias/open-garage", "copias/open-garage")],
)
def test_a_folder_is_relative_or_empty(written: str, kept: str) -> None:
    settings = remote_settings("sftp", _sftp(folder=written))

    assert isinstance(settings, SftpSettings)
    assert settings.folder == kept


@pytest.mark.parametrize(
    "folder",
    [
        "/home/taller",
        "../otra",
        "copias/../../otra",
        "./copias",
        "copias//dos",
        "c:\\copias",
        "a" * 201,
        "copias\n",
    ],
)
def test_a_folder_never_leaves_the_account(folder: str) -> None:
    assert _fields("sftp", _sftp(folder=folder)) == ["folder"]


def test_a_host_key_keeps_every_key_and_drops_comments() -> None:
    """ssh-keyscan imprime una linea por tipo de clave, y comentarios con `#`."""
    rsa = f"copias.example.net ssh-rsa {_key('ssh-rsa')}"
    printed = f"# copias.example.net:22 SSH-2.0-OpenSSH\n{HOST_KEY} un comentario\n\n{rsa}\n"
    settings = remote_settings("sftp", _sftp(host_key=printed))

    assert isinstance(settings, SftpSettings)
    assert settings.host_key == f"{HOST_KEY}\n{rsa}"


def test_on_another_port_the_host_key_names_it() -> None:
    """Como lo imprime ssh-keyscan -p 23."""
    line = f"[copias.example.net]:23 ecdsa-sha2-nistp256 {_key('ecdsa-sha2-nistp256')}"
    settings = remote_settings("sftp", _sftp(port=23, host_key=line))

    assert isinstance(settings, SftpSettings)
    assert settings.port == 23
    assert _fields("sftp", _sftp(port=23)) == ["host_key"]


@pytest.mark.parametrize(
    "host_key",
    [
        "",
        "# solo un comentario",
        "copias.example.net ssh-ed25519",
        f"otro.example.net ssh-ed25519 {ED25519}",
        f"copias.example.net ssh-dss {_key('ssh-dss')}",
        f"copias.example.net ssh-rsa {ED25519}",
        "copias.example.net ssh-ed25519 no-es-base64!",
        f"copias.example.net ssh-ed25519 {_key('ssh-ed25519', b'')}",
        f"copias.example.net\tssh-ed25519 {ED25519}",
        f"{HOST_KEY}\n" * 200,
    ],
)
def test_a_host_key_is_what_ssh_keyscan_prints_for_that_server(host_key: str) -> None:
    error = _rejected("sftp", _sftp(host_key=host_key))

    assert error.details == {"fields": ["host_key"]}
    assert error.message == "Pega lo que imprime ssh-keyscan para ese servidor y ese puerto"


def test_a_hashed_host_key_asks_for_ssh_keyscan_without_h() -> None:
    """Con -H no se ve de que servidor es cada clave."""
    hashed = f"|1|c2FsdA==|aGFzaA== ssh-ed25519 {ED25519}"
    error = _rejected("sftp", _sftp(host_key=hashed))

    assert error.details == {"fields": ["host_key"]}
    assert "sin -H" in error.message


def test_the_key_fingerprint_tells_keys_apart_without_revealing_them() -> None:
    first = key_fingerprint("clave-de-prueba-uno")

    assert first == key_fingerprint("clave-de-prueba-uno")
    assert first != key_fingerprint("clave-de-prueba-dos")
    assert "clave-de-prueba-uno" not in first
    assert key_folder(first) == f"{FOLDER}/{first[:8]}"
    assert FOLDER == "open-garage-exportaciones"


def test_without_a_place_there_is_no_destination() -> None:
    assert not Destination().connected


def test_a_new_destination_starts_without_uploads_or_failures() -> None:
    """No se trae nada del anterior (OPS-R015)."""
    place = RemotePlace(DestinationKind.SFTP, "copias.example.net", "open-garage")
    destination = Destination.connected_to(place, "f" * 64)

    assert destination.connected
    assert destination == Destination(place=place, key_fingerprint="f" * 64)
    assert destination.last_upload_at is None
    assert destination.last_failure_at is None
    assert destination.last_failure_reason is None
    assert Destination(last_upload_at=datetime(2026, 12, 28, tzinfo=UTC)).connected is False
