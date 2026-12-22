#!/usr/bin/env bash
# Comprueba con Docker los criterios de E1 que los tests no pueden cubrir:
# AC-001, AC-002, AC-103, AC-104, AC-202, AC-205, AC-208, AC-301 y FND-R006.
#
# Es para la CI o para una copia limpia del proyecto: crea y borra su propio .env y su
# propia carpeta data/. No toca una instalación en marcha.
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ -e .env || -e data ]]; then
    echo "Aquí ya hay un .env o una carpeta data/. Ejecuta esto en una copia limpia." >&2
    exit 1
fi

export COMPOSE_PROJECT_NAME=taller-comprobacion
SUDO=$([[ $(id -u) -eq 0 ]] || echo sudo)

limpiar() {
    local resultado=$?
    if [[ $resultado -ne 0 ]]; then docker compose logs --tail 50 || true; fi
    docker compose down --remove-orphans >/dev/null 2>&1 || true
    $SUDO rm -rf data
    rm -f .env
    exit "$resultado"
}
trap limpiar EXIT

fallo() {
    echo "FALLO  $1" >&2
    exit 1
}

en_api() {
    docker compose exec -T api python -c "$1"
}

clave=$(head -c 48 /dev/urandom | base64 | tr -d '\n/+=')
sed "s/^SECRET_KEY=.*/SECRET_KEY=$clave/" .env.example > .env
mkdir -p data/storage data/backups
$SUDO chown -R 1000:1000 data

docker compose up -d --build
en_api "import urllib.request as u; u.urlopen('http://localhost:8000/health/ready')" \
    || fallo "AC-001 y AC-301: la aplicación no está lista"
curl -fsS http://127.0.0.1:8080/ | grep -q "Taller Docs" || fallo "AC-001: la web no responde"
echo "OK     AC-001 y AC-301: arranca desde cero, sin IA"

if docker ps --filter "label=com.docker.compose.project=$COMPOSE_PROJECT_NAME" \
    --format '{{.Ports}}' | grep -E '(0\.0\.0\.0|\[::\]):'; then
    fallo "FND-R006: hay puertos abiertos a la red"
fi
echo "OK     FND-R006: ningún puerto abierto a la red"

curl -s -o /dev/null -H "Cookie: session=SESIONFALSA" "http://127.0.0.1:8080/api/x?q=1234ABC"
if docker compose logs | grep -E "1234ABC|SESIONFALSA"; then
    fallo "AC-205: hay datos sensibles en los registros"
fi
echo "OK     AC-205: los registros no guardan lo que se busca"

codigo=$(head -c 2000000 /dev/zero | curl -s -o /dev/null -w '%{http_code}' \
    --data-binary @- http://127.0.0.1:8080/api/v1/sessions || true)
[[ $codigo == 413 ]] || fallo "AC-208: la web admite envíos demasiado grandes ($codigo)"
echo "OK     AC-208: la web rechaza los envíos demasiado grandes"

# Un cambio en .env recrea la API. Hasta que la web la encuentra responde 502, y curl reintenta.
sed -i 's/^LOG_LEVEL=.*/LOG_LEVEL=WARNING/' .env
docker compose up -d
codigo=$(curl -s -o /dev/null -w '%{http_code}' --retry 5 --retry-connrefused \
    http://127.0.0.1:8080/api/v1/sessions/current || true)
[[ $codigo == 401 ]] || fallo "AC-104: la web no llega a la API después de recrearla ($codigo)"
echo "OK     AC-104: la web vuelve a llegar a la API después de recrearla"

docker compose stop worker >/dev/null 2>&1
[[ $(docker inspect -f '{{.State.ExitCode}}' taller-worker) == 0 ]] \
    || fallo "AC-103: el worker no se detiene limpiamente"
echo "OK     AC-103: el worker se detiene limpiamente"

en_api "import sqlite3, pathlib
pathlib.Path('/data/storage/marca').write_text('ok')
db = sqlite3.connect('/data/taller.db'); db.execute('CREATE TABLE marca (id)'); db.commit()"
docker compose down >/dev/null 2>&1
docker compose up -d
en_api "import sqlite3, pathlib
assert pathlib.Path('/data/storage/marca').read_text() == 'ok'
sqlite3.connect('/data/taller.db').execute('SELECT id FROM marca')" \
    || fallo "AC-002: se han perdido datos"
echo "OK     AC-002: los datos sobreviven al recrear los contenedores"

docker compose down >/dev/null 2>&1
$SUDO rm -f data/taller.db-wal data/taller.db-shm
echo "esto no es una base de datos" | $SUDO tee data/taller.db >/dev/null
if docker compose up -d >/dev/null 2>&1; then fallo "AC-202: ha arrancado con la migración fallida"; fi
[[ -z $(docker compose ps --services --status running) ]] \
    || fallo "AC-202: hay servicios en marcha tras fallar la migración"
echo "OK     AC-202: si la migración falla, no arranca nada"
