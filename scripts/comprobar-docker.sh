#!/usr/bin/env bash
# Comprueba con Docker los criterios de E1 que los tests no pueden cubrir:
# AC-001, AC-002, AC-103, AC-104, AC-202, AC-205, AC-208, AC-301, AC-403 y FND-R006.
# De documents, AC-117. De ingestion, AC-006 y AC-301. De ops, AC-001.
# Con CON_NAVEGADOR=1, también los recorridos de la web. Piden Node 24, las dependencias de
# frontend/ y un navegador: npx playwright install chromium.
#
# Es para la CI o para una copia limpia del proyecto: crea y borra su propio .env y su
# propia carpeta data/. No toca una instalación en marcha.
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ -e .env || -e data || -e red-local || -e docker-compose.override.yml ]]; then
    echo "Aquí ya hay una instalación. Ejecuta esto en una copia limpia." >&2
    exit 1
fi

export COMPOSE_PROJECT_NAME=taller-comprobacion
SUDO=$([[ $(id -u) -eq 0 ]] || echo sudo)
temporal=$(mktemp -d)

limpiar() {
    local resultado=$?
    if [[ $resultado -ne 0 ]]; then docker compose logs --tail 50 || true; fi
    docker compose down --remove-orphans >/dev/null 2>&1 || true
    $SUDO rm -rf data
    rm -rf .env red-local docker-compose.override.yml "$temporal"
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
# La de cifrar lo que se exporta: sin ella, los recorridos no pueden exportar ni importar.
cifrado=$(head -c 33 /dev/urandom | base64 | tr -d '\n/+=')
# Con la hora a 0, la primera copia diaria se hace nada más arrancar.
sed -e "s/^SECRET_KEY=.*/SECRET_KEY=$clave/" -e "s/^BACKUP_HOUR=.*/BACKUP_HOUR=0/" \
    -e "s/^BACKUP_ENCRYPTION_KEY=.*/BACKUP_ENCRYPTION_KEY=$cifrado/" .env.example > .env
mkdir -p data/storage data/backups
$SUDO chown -R 1000:1000 data

docker compose up -d --build
en_api "import urllib.request as u; u.urlopen('http://localhost:8000/health/ready')" \
    || fallo "AC-001 y AC-301: la aplicación no está lista"
curl -fsS http://127.0.0.1:8080/ | grep -q "Open Garage" || fallo "AC-001: la web no responde"
echo "OK     AC-001 y AC-301: arranca desde cero, sin IA"

if docker ps --filter "label=com.docker.compose.project=$COMPOSE_PROJECT_NAME" \
    --format '{{.Ports}}' | grep -E '(0\.0\.0\.0|\[::\]):'; then
    fallo "FND-R006: hay puertos abiertos a la red"
fi
echo "OK     FND-R006: ningún puerto abierto a la red"

copia_diaria() { compgen -G "data/backups/copias/*-diaria/lista.json" >/dev/null; }
for _ in $(seq 60); do copia_diaria && break; sleep 1; done
copia_diaria || fallo "AC-001 de ops: no se ha hecho la copia diaria"
# Su red es solo suya: sale al destino, y nadie más está en ella (ADR-0025).
red_copias="${COMPOSE_PROJECT_NAME}_salida-copias"
[[ $(docker inspect -f '{{.HostConfig.NetworkMode}} {{.HostConfig.Memory}}' taller-copias) \
    == "$red_copias $((256 * 1024 ** 2))" ]] || fallo "ops: las copias no van por su red, o sin tope"
[[ $(docker network inspect -f '{{range .Containers}}{{.Name}} {{end}}' "$red_copias") \
    == "taller-copias " ]] || fallo "ops: hay otros contenedores en la red de las copias"
echo "OK     AC-001 de ops: la copia diaria se hace sola, en su red y con tope de memoria"

curl -s -o /dev/null -H "Cookie: session=SESIONFALSA" "http://127.0.0.1:8080/api/x?q=1234ABC"
if docker compose logs | grep -E "1234ABC|SESIONFALSA"; then
    fallo "AC-205: hay datos sensibles en los registros"
fi
echo "OK     AC-205: los registros no guardan lo que se busca"

codigo=$(head -c 2000000 /dev/zero | curl -s -o /dev/null -w '%{http_code}' \
    --data-binary @- http://127.0.0.1:8080/api/v1/sessions || true)
[[ $codigo == 413 ]] || fallo "AC-208: la web admite envíos demasiado grandes ($codigo)"
echo "OK     AC-208: la web rechaza los envíos demasiado grandes"

# Una cuenta que solo existe en esta comprobación.
contrasena=$(head -c 24 /dev/urandom | base64 | tr -d '\n/+=')
en_api "from app.config import get_settings; from app.container import Container
Container(get_settings()).admin_accounts.create('Taller de prueba', 'prueba', '$contrasena')"
api=http://127.0.0.1:8080/api/v1
sesion=$temporal/sesion
curl -fsS -o /dev/null -c "$sesion" -H 'Content-Type: application/json' \
    -d "{\"username\": \"prueba\", \"password\": \"$contrasena\"}" "$api/sessions"
categoria=$(curl -fsS -b "$sesion" "$api/categories?limit=1" | grep -oE '"id":"[^"]+"' | cut -d'"' -f4)
memoria_maxima() {
    en_api "print(next(l.split()[1] for l in open('/proc/1/status') if l.startswith('VmHWM')))"
}
{ printf '%%PDF-1.4\n'; head -c 150000000 /dev/zero; } > "$temporal/grande.pdf"
antes=$(memoria_maxima)
codigo=$(curl -s -o /dev/null -w '%{http_code}' -b "$sesion" -F "file=@$temporal/grande.pdf" \
    -F title=Grande -F kind=manual -F "category_id=$categoria" "$api/documents" || true)
[[ $codigo == 201 ]] || fallo "AC-117: no se puede subir un documento de 150 MB ($codigo)"
crece=$(( $(memoria_maxima) - antes ))
[[ $crece -lt 50000 ]] || fallo "AC-117: la memoria de la API crece $crece KB al subir 150 MB"
echo "OK     AC-117 de documents: se suben 150 MB sin llenar la memoria"

# Con la imagen del worker de verdad: que lleva LibreOffice y que no necesita la red.
[[ $(docker inspect -f '{{.HostConfig.NetworkMode}} {{.HostConfig.Memory}}' taller-worker) \
    == "none $((1024 ** 3))" ]] || fallo "ingestion: el worker tiene red, o memoria sin tope"
{
    cat backend/tests/integration/office_support.py
    echo 'import sys; sys.stdout.buffer.write(a_word(paragraph("Culata")))'
} | docker compose exec -T api python - > "$temporal/guia.docx"
documento=$(curl -fsS -b "$sesion" -F "file=@$temporal/guia.docx" -F title=Guia -F kind=guide \
    -F "category_id=$categoria" "$api/documents" | grep -oE '"id":"[^"]+"' | head -1 | cut -d'"' -f4)
for _ in {1..60}; do
    curl -fsS -b "$sesion" "$api/documents/$documento" | grep -q '"state":"pending"' || break
    sleep 1
done
[[ $(curl -fsS -b "$sesion" "$api/documents/$documento/pdf" | head -c 5) == "%PDF-" ]] \
    || fallo "AC-006 de ingestion: un Word no se convierte a PDF"
echo "OK     AC-006 y AC-301 de ingestion: un Word se ve en PDF, con el worker sin red"

if [[ ${CON_NAVEGADOR:-} == 1 ]]; then
    (
        cd frontend
        E2E_BASE_URL=http://127.0.0.1:8080 E2E_USERNAME=prueba E2E_PASSWORD="$contrasena" npm run e2e
    ) || fallo "web: falla algún recorrido con el navegador"
    echo "OK     web: los recorridos con el navegador"
fi

# Un cambio en .env recrea la API. Hasta que la web la encuentra responde 502, y curl reintenta.
sed -i 's/^LOG_LEVEL=.*/LOG_LEVEL=WARNING/' .env
docker compose up -d
codigo=$(curl -s -o /dev/null -w '%{http_code}' --retry 5 --retry-connrefused \
    http://127.0.0.1:8080/api/v1/sessions/current || true)
[[ $codigo == 401 ]] || fallo "AC-104: la web no llega a la API después de recrearla ($codigo)"
echo "OK     AC-104: la web vuelve a llegar a la API después de recrearla"

# Abrir la web a la red local con el programa del manual, y volver a cerrarla.
direccion=$(ip -4 route get 1.1.1.1 | sed -n 's/.* src \([0-9.]*\).*/\1/p')
bash scripts/abrir-red-local.sh "$direccion" >/dev/null || fallo "AC-403: no se abre a la red local"
cifrada() {
    curl -sS -o /dev/null -w '%{http_code}' --cacert red-local/certificado.pem "https://$direccion:8443$1"
}
[[ $(cifrada /) == 200 && $(cifrada /api/v1/sessions/current) == 401 ]] \
    || fallo "AC-403: la web no responde cifrada en la red local"
if curl -s -o /dev/null --max-time 5 "http://$direccion:8080/"; then
    fallo "AC-403: la web también está abierta sin cifrar"
fi
huella=$(sha256sum red-local/clave.pem)
if bash scripts/abrir-red-local.sh "$direccion" 2>/dev/null; then fallo "AC-403: repite el certificado"; fi
[[ $(sha256sum red-local/clave.pem) == "$huella" ]] || fallo "AC-403: ha cambiado el certificado"
$SUDO rm -rf red-local docker-compose.override.yml
docker compose up -d >/dev/null 2>&1
if curl -sk -o /dev/null --max-time 5 "https://$direccion:8443/"; then fallo "AC-403: sigue abierta"; fi
echo "OK     AC-403: se abre a la red local, solo cifrada, y se vuelve a cerrar"

docker compose stop worker >/dev/null 2>&1
[[ $(docker inspect -f '{{.State.ExitCode}}' taller-worker) == 0 ]] \
    || fallo "AC-103: el worker no se detiene limpiamente"
echo "OK     AC-103: el worker se detiene limpiamente"

docker compose stop copias >/dev/null 2>&1
[[ $(docker inspect -f '{{.State.ExitCode}}' taller-copias) == 0 ]] \
    || fallo "ops: el servicio de copias no se detiene limpiamente"
echo "OK     ops: el servicio de copias se detiene limpiamente"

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
