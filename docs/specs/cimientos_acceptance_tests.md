# Criterios de aceptación — `cimientos`

> Fuente de verdad de los tests (`TEST-R002`). No se modifican para que pasen
> (`TEST-R001`).

## Camino feliz

### AC-001 — Primer arranque
- **Dado** un equipo sin datos y un `.env` válido
- **Cuando** se ejecuta `docker compose up`
- **Entonces** se crea la base de datos, y `/health/ready` responde 200.

### AC-002 — Los datos sobreviven
- **Dado** una base de datos y un fichero en el almacén
- **Cuando** se borran y recrean los contenedores
- **Entonces** ambos siguen ahí.

### AC-003 — Actualización con migración pendiente
- **Dado** una base de datos con una revisión anterior
- **Cuando** se arranca la versión nueva
- **Entonces** se guarda la copia previa, se migra y después arrancan la API y el worker.

### AC-004 — Comprobaciones automáticas
- **Dado** un pull request en GitHub
- **Cuando** se ejecuta la CI
- **Entonces** pasan linters, tipos, capas, tests y construcción de imágenes.

## Casos límite

### AC-101 — Arranque sin cambios pendientes
- **Dado** una base de datos al día
- **Cuando** se arranca
- **Entonces** no se crea ninguna copia previa.

### AC-102 — Límite de copias previas
- **Dado** cinco copias previas
- **Cuando** se guarda otra
- **Entonces** se borra la más antigua y quedan cinco.

### AC-103 — Parada del worker
- **Dado** el worker en marcha
- **Cuando** Docker pide que pare
- **Entonces** termina en menos de 10 segundos y sin error.

### AC-104 — Cambio de versión o de configuración
- **Dado** la aplicación en marcha
- **Cuando** cambia `.env` o la versión de la API y se ejecuta `docker compose up -d`
- **Entonces** la web vuelve a llegar a la API en menos de 30 segundos, sin reiniciar nada a
  mano.

## Casos de error

### AC-201 — Clave de sesión inválida
- **Dado** una `SECRET_KEY` demasiado corta
- **Cuando** se arranca
- **Entonces** no arranca, y el mensaje nombra `SECRET_KEY` sin mostrar su valor.

### AC-202 — Migración fallida
- **Dado** una migración que falla
- **Cuando** se arranca
- **Entonces** no arrancan la API ni el worker, y la copia previa se conserva.

### AC-203 — Almacén sin permiso de escritura
- **Dado** un `STORAGE_ROOT` de solo lectura
- **Cuando** se consulta `/health/ready`
- **Entonces** responde 503, con `storage` en `error` y sin mostrar la ruta.

### AC-204 — Error inesperado
- **Dado** un fallo no previsto al atender una petición
- **Cuando** se responde
- **Entonces** el usuario recibe `internal_error` con el `request_id`, y el detalle queda
  solo en el registro.

### AC-205 — Datos sensibles fuera de los registros
- **Dado** una petición con `?q=1234ABC` y una cookie de sesión
- **Cuando** se revisan los registros de la API y de nginx
- **Entonces** no aparece ninguno de los dos valores.

### AC-206 — Petición con formato incorrecto
- **Dado** un campo con un valor no válido
- **Cuando** se responde 422
- **Entonces** se nombra el campo, sin repetir el valor recibido.

### AC-207 — Documentación de la API cerrada en producción
- **Dado** `APP_ENV=production`
- **Cuando** se pide `/api/docs` o `/api/openapi.json`
- **Entonces** responde 404.

### AC-208 — Envío demasiado grande
- **Dado** un envío de 2 MB a una ruta que no sube documentos, sin sesión
- **Cuando** llega a la web
- **Entonces** responde 413 sin pasárselo a la API.

### AC-209 — Actualización interrumpida
- **Dado** una actualización con varias migraciones que falla o se corta a la mitad
- **Cuando** se corrige la causa y se vuelve a arrancar
- **Entonces** se completa sin restaurar la copia, porque la base de datos seguía como estaba.

## Degradación

### AC-301 — Sin IA y sin internet
- **Dado** `LLM_ENABLED=false`, sin Ollama y sin salida a internet
- **Cuando** se arranca con las imágenes ya construidas
- **Entonces** `/health/ready` responde 200.

## Comprobaciones manuales en el servidor

### AC-401 — Nada expuesto
- **Dado** la aplicación en marcha
- **Cuando** se prueba desde otro equipo de casa la IP del servidor en los puertos 8000,
  11434 y el de la web
- **Entonces** ninguno responde.

### AC-402 — Acceso por Tailscale
- **Dado** el servidor compartido con una segunda cuenta
- **Cuando** esa persona abre la dirección HTTPS desde fuera de casa
- **Entonces** carga con certificado válido y no ve ningún otro equipo de la red.
- **Y** con internet cortado, los equipos de casa siguen entrando por esa dirección. Si no
  es así, hay que revisar ADR-0015 antes de E12.

### AC-403 — Abrirla a la red local
- **Dado** la aplicación en marcha
- **Cuando** se ejecuta `bash scripts/abrir-red-local.sh` con la dirección del servidor
- **Entonces** crea un certificado y `docker-compose.override.yml`, y la web responde cifrada en el puerto
  8443 de esa dirección. Sin cifrar sigue sin responder.
- **Y** enseña la dirección que hay que abrir y la huella del certificado.
- **Y** solo admite direcciones de red local. Si ya hay un certificado, o un
  `docker-compose.override.yml` hecho a mano, no lo toca y explica qué hacer.
- **Y** al borrar lo que ha creado y volver a arrancar, se cierra.

## Cómo se comprueba cada uno

| Criterios | Dónde |
|---|---|
| AC-101, 102, 201, 203, 204, 206, 207 | `backend/tests/` |
| AC-001, 002, 103, 104, 202, 205, 208, 301 | `scripts/comprobar-docker.sh`; todos salvo AC-002, AC-104 y AC-208, también en `backend/tests/` |
| AC-003, AC-209 | `backend/tests/integration/test_migrations.py` |
| AC-004 | GitHub Actions |
| AC-401, 402 | A mano, en el servidor |
| AC-403 | `scripts/comprobar-docker.sh`, en la CI |

## Trazabilidad

| Regla | Criterios |
|---|---|
| `FND-R001` | AC-201 |
| `FND-R002` | AC-001, AC-003, AC-101, AC-102 |
| `FND-R003` | AC-202, AC-209 |
| `FND-R004` | AC-204, AC-206 |
| `FND-R005` | AC-205 |
| `FND-R006` | AC-401, AC-402, AC-403 |
| `FND-R007` | AC-203 |
| `ARCH-R001`, `ARCH-R002` | AC-004 |
| `ARCH-R004` | AC-103 |
| `ARCH-R008` | AC-301 |
| `SEC-R005` | AC-207 |
| `SEC-R007` | AC-402, AC-403 |
| `DATA-R008` | AC-002 |
