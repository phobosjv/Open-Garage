#!/usr/bin/env bash
# Abre la web a la red local, siempre cifrada (ADR-0022):
#
#   bash scripts/abrir-red-local.sh 192.168.1.50
#
# La dirección es la de este equipo en su red. Crea un certificado en red-local/, escribe
# docker-compose.override.yml y vuelve a arrancar la web. Nada de eso se guarda en git. No sustituye
# un certificado ni una configuración que ya existan.
set -euo pipefail
cd "$(dirname "$0")/.."

CARPETA=red-local
AJUSTES=docker-compose.override.yml

parar() {
    echo "$1" >&2
    exit 1
}

# Solo direcciones de una red local: con una pública, quedaría abierta a todo internet (SEC-R007).
direccion=${1:-}
numero='(25[0-5]|2[0-4][0-9]|1[0-9][0-9]|[1-9]?[0-9])'
[[ $direccion =~ ^(10\.$numero|192\.168|172\.(1[6-9]|2[0-9]|3[01]))(\.$numero){2}$ ]] || parar \
    "Escribe detrás la dirección de este equipo en su red local. Por ejemplo: 192.168.1.50"
command -v openssl >/dev/null || parar "Falta openssl. Instálalo y repite la orden."
[[ -e .env ]] || parar "Falta .env: instala antes la aplicación."
[[ ! -e $CARPETA ]] || parar "Ya hay un certificado en $CARPETA/. Si ha caducado o ha cambiado la \
dirección de este equipo, borra esa carpeta y repite la orden."

lineas="services:
  web:
    ports:
      - \"0.0.0.0:8443:443\"
    volumes:
      - ./$CARPETA:/etc/nginx/$CARPETA:ro"
if [[ -e $AJUSTES ]] && ! grep -q "/etc/nginx/$CARPETA" "$AJUSTES"; then
    parar "Ya tienes un $AJUSTES. Añádele estas líneas y repite la orden:

$lineas"
fi

# Si algo falla, no queda un certificado a medias.
umask 077
nueva=$(mktemp -d "./$CARPETA.XXXXXX")
trap 'rm -rf "$nueva"' EXIT
cat > "$nueva/openssl.cnf" <<FIN
[req]
distinguished_name = nombre
x509_extensions = uso
prompt = no
[nombre]
CN = Open Garage
[uso]
basicConstraints = critical, CA:FALSE
extendedKeyUsage = serverAuth
subjectAltName = IP:$direccion, IP:127.0.0.1, DNS:localhost
FIN
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -sha256 -days 730 \
    -config "$nueva/openssl.cnf" -keyout "$nueva/clave.pem" -out "$nueva/certificado.pem" \
    2> "$nueva/aviso" || parar "openssl no ha podido crear el certificado: $(cat "$nueva/aviso")"
rm "$nueva/openssl.cnf" "$nueva/aviso"
cat > "$nueva/nginx.conf" <<FIN
listen 443 ssl;
ssl_certificate /etc/nginx/$CARPETA/certificado.pem;
ssl_certificate_key /etc/nginx/$CARPETA/clave.pem;
FIN
mv "$nueva" "$CARPETA"

[[ -e $AJUSTES ]] || (umask 022 && echo "$lineas" > "$AJUSTES")
docker compose up -d --force-recreate web || parar "
El certificado y $AJUSTES están escritos, pero la web no ha arrancado. Cuando lo arregles, ejecuta:
docker compose up -d"

puerto=$(grep -oE '[0-9]+:443' "$AJUSTES" | head -1 | cut -d: -f1)
huella=$(openssl x509 -in "$CARPETA/certificado.pem" -noout -fingerprint -sha256)
# La que enseña la web a quien entra desde fuera.
servida() {
    timeout 3 openssl s_client -connect "$direccion:$puerto" </dev/null 2>/dev/null \
        | openssl x509 -noout -fingerprint -sha256 2>/dev/null
}
for _ in {1..20}; do
    [[ $(servida) != "$huella" ]] || break
    sleep 1
done
[[ $(servida) == "$huella" ]] || parar "
La web no responde en https://$direccion:$puerto. Comprueba que esa es la dirección de este equipo. Si
acabas de actualizar la aplicación, ejecuta: docker compose up -d --build"

echo "
Listo. Desde los equipos de tu red, abre:

  https://$direccion:$puerto

Cada navegador avisará la primera vez, porque no conoce el certificado. Antes de seguir adelante,
comprueba que su huella SHA-256 es esta:

  ${huella#*=}

Vale dos años. No abras el puerto $puerto en el router."
