"""El destino de las copias fuera del servidor: S3 o SFTP, uno cada vez (ADR-0025).

Sus datos los escribe el `admin` en el panel. Aqui se comprueban, y un error nunca repite lo
escrito: puede ser un secreto (ops_contracts.md, `PUT /api/v1/backup-destination`).
"""

from __future__ import annotations

import base64
import hashlib
import ipaddress
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from urllib.parse import urlsplit

from app.contexts.ops.domain.backup import FailureReason
from app.shared.errors import ValidationError

# Dentro del bucket o de la carpeta. Debajo, una carpeta por clave (ops_contracts.md).
FOLDER = "open-garage-exportaciones"
DEFAULT_SFTP_PORT = 22
_FINGERPRINT_PREFIX = "open-garage:"
_KEY_FOLDER_LENGTH = 8

# Tambien los que cortan una linea fuera de ASCII.
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]")
_WORD = re.compile(r"\S+")
_REGION = re.compile(r"[a-z0-9-]{0,32}")
_BUCKET = re.compile(r"[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]")
_LABEL = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
_HOST_NAME = re.compile(rf"(?=.{{1,253}}$){_LABEL}(?:\.{_LABEL})*")
_MAX_ENDPOINT = 255
_MAX_SECRET = 256
_MAX_USER = 128
_MAX_FOLDER = 200
_MAX_HOST_KEY = 16384
# Los tipos de clave de un servidor SSH que acepta rclone.
_KEY_TYPES = frozenset(
    ("ssh-ed25519", "ecdsa-sha2-nistp256", "ecdsa-sha2-nistp384", "ecdsa-sha2-nistp521", "ssh-rsa")
)
_HOST_KEY_MESSAGE = "Pega lo que imprime ssh-keyscan para ese servidor y ese puerto"

Value = str | int | None
Values = Mapping[str, Value]


class DestinationKind(StrEnum):
    S3 = "s3"
    SFTP = "sftp"


@dataclass(frozen=True)
class RemotePlace:
    """Donde esta, como lo ve el panel. Nunca lleva los datos de acceso."""

    kind: DestinationKind
    host: str
    path: str  # el bucket o la carpeta


@dataclass(frozen=True, kw_only=True)
class S3Settings:
    endpoint: str  # https:// y el servidor, nada mas
    region: str
    bucket: str
    access_key_id: str = field(repr=False)
    secret_access_key: str = field(repr=False)

    @property
    def place(self) -> RemotePlace:
        return RemotePlace(DestinationKind.S3, urlsplit(self.endpoint).netloc, self.bucket)


@dataclass(frozen=True, kw_only=True)
class SftpSettings:
    host: str
    port: int
    user: str
    password: str = field(repr=False)
    folder: str
    host_key: str  # las lineas de ssh-keyscan que valen, una por clave

    @property
    def place(self) -> RemotePlace:
        return RemotePlace(DestinationKind.SFTP, self.host, self.folder)


RemoteSettings = S3Settings | SftpSettings


@dataclass(frozen=True, kw_only=True)
class Destination:
    """Lo que se sabe del destino, en estado.db (OPS-R011). Sin sitio, no hay destino."""

    place: RemotePlace | None = None
    key_fingerprint: str | None = None
    last_upload_at: datetime | None = None
    last_failure_at: datetime | None = None
    last_failure_reason: FailureReason | None = None

    @property
    def connected(self) -> bool:
        return self.place is not None

    @classmethod
    def connected_to(cls, place: RemotePlace, key_fingerprint: str) -> Destination:
        """Uno nuevo empieza sin subidas ni fallos: no se trae nada del anterior (OPS-R015)."""
        return cls(place=place, key_fingerprint=key_fingerprint)


def key_fingerprint(key: str) -> str:
    """Para notar que la clave ha cambiado. No es la clave, ni sirve para sacarla."""
    return hashlib.sha256(f"{_FINGERPRINT_PREFIX}{key}".encode()).hexdigest()


def key_folder(fingerprint: str) -> str:
    """Con otra clave se empieza en otra carpeta, y la de antes no se toca."""
    return f"{FOLDER}/{fingerprint[:_KEY_FOLDER_LENGTH]}"


def remote_settings(kind: str, values: Values) -> RemoteSettings:
    """Los datos de un destino, comprobados.

    Si alguno no vale, ValidationError con todos los que no valen. Un dato del otro tipo de
    destino tampoco vale.
    """
    chosen = _kind(kind)
    own = _S3_FIELDS if chosen is DestinationKind.S3 else _SFTP_FIELDS
    given = {name for name, value in values.items() if value is not None}
    foreign = sorted(given - own)
    if foreign:
        raise ValidationError("Ese dato no es de este tipo de destino", {"fields": foreign})
    if chosen is DestinationKind.S3:
        return _s3(values)
    return _sftp(values)


class _InvalidFieldError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def _kind(kind: str) -> DestinationKind:
    try:
        return DestinationKind(kind)
    except ValueError:
        raise ValidationError("Elige S3 o SFTP", {"fields": ["kind"]}) from None


def _s3(values: Values) -> S3Settings:
    found, problems = _checked(values, _S3_CHECKS)
    if problems:
        raise _invalid(problems)
    return S3Settings(
        endpoint=str(found["endpoint"]),
        region=str(found["region"]),
        bucket=str(found["bucket"]),
        access_key_id=str(found["access_key_id"]),
        secret_access_key=str(found["secret_access_key"]),
    )


def _sftp(values: Values) -> SftpSettings:
    """La huella se mira contra el servidor y el puerto, si estos valen."""
    found, problems = _checked(values, _SFTP_CHECKS)
    host, port = found.get("host"), found.get("port")
    try:
        found["host_key"] = _host_key(
            values.get("host_key"),
            None if host is None else str(host),
            None if port is None else int(port),
        )
    except _InvalidFieldError as invalid:
        problems["host_key"] = invalid.message
    if problems:
        raise _invalid(problems)
    return SftpSettings(
        host=str(found["host"]),
        port=int(found["port"]),
        user=str(found["user"]),
        password=str(found["password"]),
        folder=str(found["folder"]),
        host_key=str(found["host_key"]),
    )


Check = Callable[[Value], str | int]


def _checked(
    values: Values, checks: Mapping[str, Check]
) -> tuple[dict[str, str | int], dict[str, str]]:
    found: dict[str, str | int] = {}
    problems: dict[str, str] = {}
    for name, check in checks.items():
        try:
            found[name] = check(values.get(name))
        except _InvalidFieldError as invalid:
            problems[name] = invalid.message
    return found, problems


def _invalid(problems: Mapping[str, str]) -> ValidationError:
    """Con uno, su motivo. Con varios, que se miren los marcados."""
    fields = list(problems)
    if len(fields) == 1:
        return ValidationError(problems[fields[0]], {"fields": fields})
    return ValidationError("Hay datos que no valen. Revisa los marcados", {"fields": fields})


def _text(value: Value) -> str:
    """Lo que falta cuenta como vacio."""
    if value is None:
        return ""
    if not isinstance(value, str):
        raise _InvalidFieldError("Aquí va un texto")
    return value


def _line(value: Value, message: str) -> str:
    """Una linea, sin caracteres de control. Los espacios de los extremos se quitan: suelen venir
    al pegarlo."""
    text = _text(value)
    if _CONTROL.search(text):
        raise _InvalidFieldError(message)
    return text.strip(" ")


def _word(value: Value, *, limit: int, message: str) -> str:
    """Sin espacios."""
    text = _line(value, message)
    if len(text) > limit or not _WORD.fullmatch(text):
        raise _InvalidFieldError(message)
    return text


def _endpoint(value: Value) -> str:
    message = (
        "La dirección empieza por https:// y lleva solo el servidor, con su puerto si hace falta"
    )
    text = _line(value, message)
    try:
        parts = urlsplit(text)
        port = parts.port  # uno que no es un numero, o que se sale, lanza ValueError
    except ValueError:
        raise _InvalidFieldError(message) from None
    extra = parts.query or parts.fragment or "@" in parts.netloc or parts.netloc.endswith(":")
    plain = parts.path in ("", "/") and not extra and port != 0
    if len(text) > _MAX_ENDPOINT or parts.scheme != "https" or not plain:
        raise _InvalidFieldError(message)
    if not _is_host(parts.hostname or ""):
        raise _InvalidFieldError(message)
    return f"https://{parts.netloc}"


def _region(value: Value) -> str:
    message = "La región lleva solo letras minúsculas, cifras y guiones"
    text = _line(value, message)
    if not _REGION.fullmatch(text):
        raise _InvalidFieldError(message)
    return text


def _bucket(value: Value) -> str:
    message = (
        "El bucket lleva de 3 a 63 letras minúsculas, cifras, puntos y guiones, y empieza y acaba "
        "con letra o cifra"
    )
    text = _line(value, message)
    if not _BUCKET.fullmatch(text):
        raise _InvalidFieldError(message)
    return text


def _access_key_id(value: Value) -> str:
    return _word(value, limit=_MAX_SECRET, message="Escribe la clave, sin espacios")


def _secret_access_key(value: Value) -> str:
    return _word(value, limit=_MAX_SECRET, message="Escribe el secreto de la clave, sin espacios")


def _host(value: Value) -> str:
    message = "Escribe el nombre del servidor o su IP, sin usuario ni puerto"
    text = _line(value, message)
    if not _is_host(text):
        raise _InvalidFieldError(message)
    return text


def _is_host(text: str) -> bool:
    try:
        ipaddress.ip_address(text)
    except ValueError:
        return _HOST_NAME.fullmatch(text) is not None
    return True


def _port(value: Value) -> int:
    if value is None:
        return DEFAULT_SFTP_PORT
    # Un booleano tambien es un int en Python, y no es un puerto.
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 65535:
        raise _InvalidFieldError("El puerto es un número del 1 al 65535")
    return value


def _user(value: Value) -> str:
    return _word(value, limit=_MAX_USER, message="Escribe el usuario, sin espacios")


def _password(value: Value) -> str:
    """Tal cual: un espacio puede ser parte de ella."""
    text = _text(value)
    if not 1 <= len(text) <= _MAX_SECRET or _CONTROL.search(text):
        raise _InvalidFieldError("Escribe la contraseña")
    return text


def _folder(value: Value) -> str:
    """Dentro de la carpeta de la cuenta: nada que suba ni salga de ella."""
    message = "La carpeta va dentro de la tuya: sin empezar por /, sin .. y sin \\"
    text = _line(value, message)
    if len(text) > _MAX_FOLDER or "\\" in text or text.startswith("/"):
        raise _InvalidFieldError(message)
    parts = text.rstrip("/").split("/") if text else []
    if any(part in ("", ".", "..") for part in parts):
        raise _InvalidFieldError(message)
    return "/".join(parts)


def _host_key(value: Value, host: str | None, port: int | None) -> str:
    """Las lineas que imprime ssh-keyscan. Las de `#` son sus comentarios, y no cuentan."""
    text = _text(value)
    lines = [line.strip() for line in text.splitlines()]
    entries = [line for line in lines if line and not line.startswith("#")]
    if not entries or len(text) > _MAX_HOST_KEY or any(_CONTROL.search(line) for line in lines):
        raise _InvalidFieldError(_HOST_KEY_MESSAGE)
    return "\n".join(_known_host(entry, host, port) for entry in entries)


def _known_host(entry: str, host: str | None, port: int | None) -> str:
    """Una clave del servidor: para que servidor es, su tipo y la clave."""
    parts = entry.split()
    if len(parts) < 3:
        raise _InvalidFieldError(_HOST_KEY_MESSAGE)
    names, key_type, blob = parts[:3]
    if names.startswith("|"):
        raise _InvalidFieldError("Usa ssh-keyscan sin -H: así se ve de qué servidor es cada clave")
    if key_type not in _KEY_TYPES or not _is_key(key_type, blob):
        raise _InvalidFieldError(_HOST_KEY_MESSAGE)
    if host is None or port is None:
        return f"{names} {key_type} {blob}"
    if _marker(host, port) not in names.lower().split(","):
        raise _InvalidFieldError(_HOST_KEY_MESSAGE)
    return f"{names} {key_type} {blob}"


def _marker(host: str, port: int) -> str:
    """Como lo escribe ssh-keyscan: con el puerto, solo si no es el 22."""
    if port == DEFAULT_SFTP_PORT:
        return host.lower()
    return f"[{host.lower()}]:{port}"


def _is_key(key_type: str, blob: str) -> bool:
    """La clave empieza diciendo su tipo: asi se ve que no esta cortada ni es otra cosa."""
    try:
        raw = base64.b64decode(blob, validate=True)
    except ValueError:
        return False
    named = key_type.encode()
    length = int.from_bytes(raw[:4], "big")
    return length == len(named) and raw[4 : 4 + length] == named and len(raw) > 4 + length


_S3_CHECKS: Mapping[str, Check] = {
    "endpoint": _endpoint,
    "region": _region,
    "bucket": _bucket,
    "access_key_id": _access_key_id,
    "secret_access_key": _secret_access_key,
}
_SFTP_CHECKS: Mapping[str, Check] = {
    "host": _host,
    "port": _port,
    "user": _user,
    "password": _password,
    "folder": _folder,
}
_S3_FIELDS = frozenset(_S3_CHECKS)
# La huella se mira aparte: depende del servidor y del puerto.
_SFTP_FIELDS = frozenset({*_SFTP_CHECKS, "host_key"})
