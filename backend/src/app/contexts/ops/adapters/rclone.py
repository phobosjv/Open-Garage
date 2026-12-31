"""rclone, como lo usa `copias`: sin configuracion suya y sin nada de `.env` (SEC-R015).

Todo le llega en el entorno. Lo que quiere ofuscado pasa antes por `rclone obscure`, por su entrada:
nunca va en la linea de ordenes (ops_contracts.md, «El destino con rclone»).
"""

from __future__ import annotations

import os
import subprocess
from collections.abc import Mapping
from pathlib import Path

PROGRAM = "rclone"
QUIET = ("--log-level", "ERROR")
# Su configuracion: un fichero que no existe. Windows no admite `nul`.
_NO_CONFIG = "sin-configuracion.conf"
# De una clave RSA se piden sus firmas con SHA-2, como hacen rclone y OpenSSH.
_SIGNATURES = {"ssh-rsa": ("rsa-sha2-512", "rsa-sha2-256")}


def environment(home: Path, extra: Mapping[str, str]) -> dict[str, str]:
    """Solo lo que rclone necesita, y `extra`."""
    kept = {name: os.environ[name] for name in ("PATH", "SYSTEMROOT") if name in os.environ}
    config = str(home / _NO_CONFIG)
    return {**kept, "HOME": str(home), "RCLONE_CONFIG": config, **extra}


def remote_variables(remote: str, settings: Mapping[str, str]) -> dict[str, str]:
    """Un remoto de rclone, en las variables que lee: `RCLONE_CONFIG_<REMOTO>_<DATO>`."""
    prefix = f"RCLONE_CONFIG_{remote.upper()}_"
    return {f"{prefix}{name.upper()}": value for name, value in settings.items()}


def obscured(program: str, secret: str, home: Path) -> str:
    """La clave y la contrasena de SFTP: rclone solo las acepta asi."""
    result = subprocess.run(  # noqa: S603 - la orden es fija y el secreto va por la entrada
        [program, "obscure", "-"],
        input=secret.encode(),
        env=environment(home, {}),
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"rclone no ha preparado el secreto: codigo {result.returncode}")
    return result.stdout.decode().strip()


def host_key_algorithms(known_hosts: str) -> str:
    """Las claves que se piden al servidor SFTP: solo las de la huella, en su orden. Si puede
    elegir, rclone prefiere otras, y una que no esta en la huella la da por cambiada."""
    algorithms: dict[str, None] = {}
    for line in known_hosts.splitlines():
        key_type = line.split()[1]
        algorithms.update(dict.fromkeys(_SIGNATURES.get(key_type, (key_type,))))
    return " ".join(algorithms)
