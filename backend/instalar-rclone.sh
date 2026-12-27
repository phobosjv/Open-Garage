#!/bin/sh
# Instala rclone en una versión fija, comprobada por su sha256 (ADR-0024, ADR-0025).
# Lo usan la imagen de `copias` y la CI: la versión y sus sumas están solo aquí.
# La de Debian es de 2022 y no sabe hacer de servidor S3, que es como se prueba ese destino.
# Para cambiar de versión, las sumas están en https://downloads.rclone.org/v<versión>/SHA256SUMS.
set -eu

version=1.76.1
arquitectura=$(dpkg --print-architecture)
case "$arquitectura" in
    amd64) suma=4518e2fe43af85d241153f03e85e0fc16f52d89c07425fc500cfa23b8b59d108 ;;
    arm64) suma=9265560cfed1f2aad3f1db645cc807df1d635e7d0db276343f1f5d3dd94b9163 ;;
    *)
        echo "rclone: no hay suma para la arquitectura $arquitectura" >&2
        exit 1
        ;;
esac

paquete=$(mktemp)
trap 'rm -f "$paquete"' EXIT
# Con Python, que ya está: la imagen no lleva curl. rclone.org rechaza (403) a quien no dice
# qué programa es.
python3 - "https://downloads.rclone.org/v$version/rclone-v$version-linux-$arquitectura.deb" \
    "$paquete" <<'PYTHON'
import shutil
import sys
import urllib.request

pedido = urllib.request.Request(sys.argv[1], headers={"User-Agent": "instalar-rclone"})
with urllib.request.urlopen(pedido, timeout=120) as respuesta, open(sys.argv[2], "wb") as fichero:
    shutil.copyfileobj(respuesta, fichero)
PYTHON
echo "$suma  $paquete" | sha256sum -c -
dpkg -i "$paquete"
