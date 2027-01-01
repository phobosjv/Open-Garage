<p align="center">
  <img src="frontend/public/logo-open-garage.png" alt="Logo de Open Garage" width="256" />
</p>

# Open Garage

Repositorio local de documentación técnica de automoción para talleres de aficionados.
Centraliza manuales, esquemas y notas; los organiza por vehículo y categoría; los
indexa para poder buscarlos, y los sirve **sin depender de internet**.

Pensado para autoalojarse en un equipo pequeño de la red local. Instalable en
el móvil como PWA. El asistente de IA es **opcional**: la aplicación funciona
íntegramente con él desactivado.

---

## Stack

| Capa | Tecnología |
|---|---|
| Backend | Python 3.12 · FastAPI · SQLAlchemy 2 · Alembic |
| Datos | SQLite (WAL) + FTS5 · sqlite-vec (Fase 2) |
| Procesamiento | Worker propio · Tesseract OCR · LibreOffice (Word y Excel a PDF) |
| Frontend | React 18 · Vite · TypeScript · PWA |
| IA (opcional) | Ollama + Qwen en local, o proveedor externo con clave propia |
| Despliegue | Docker Compose |

## Arquitectura

Monolito modular hexagonal con Clean Architecture y un worker asíncrono separado,
para que el OCR y la indexación nunca bloqueen la interfaz. Las decisiones y su
porqué están en [`docs/adr/`](docs/adr/). La visión completa, en
[`CLAUDE.md`](CLAUDE.md).

---

## Puesta en marcha

Requisitos: Linux con Docker 25 o posterior, y Docker Compose. Paso a paso, y con qué hacer si algo falla,
está en el [manual de administración](frontend/public/manual-de-administracion.pdf).

```bash
# Crea .env con una clave propia en SECRET_KEY:
sed "s|^SECRET_KEY=.*|SECRET_KEY=$(head -c 48 /dev/urandom | base64)|" .env.example > .env
# Y otra en BACKUP_ENCRYPTION_KEY, que cifra las copias que exportes. Guárdala también fuera.
sed -i "s|^BACKUP_ENCRYPTION_KEY=$|&$(head -c 33 /dev/urandom | base64)|" .env

# El contenedor escribe con el usuario 1000; sin esto no podrá guardar datos.
mkdir -p data/storage data/backups
sudo chown -R 1000:1000 data

docker compose up -d --build

# Crea tu taller y tu cuenta de administrador. La contraseña no se ve al escribirla.
docker compose exec api python -m app.cli create-admin
```

La aplicación queda en `http://localhost:8080`, solo desde ese equipo. La base de datos se
actualiza sola al arrancar, con una copia previa si hay cambios.

Preparar los documentos en segundo plano puede gastar hasta 1 GB de memoria. El tope se cambia con
`WORKER_MEMORY` en `.env`.

Si olvidas la contraseña de administrador, ponle otra desde el propio equipo:

```bash
docker compose exec api python -m app.cli reset-admin-password
```

Para que otra persona administre contigo sin dejar su taller, haz de administración su cuenta de
responsable. Conserva su contraseña, y no hay orden para deshacerlo:

```bash
docker compose exec api python -m app.cli grant-admin
```

Si la búsqueda no encuentra algo que está guardado, vuelve a crear su índice. Mientras dura se puede
consultar, pero no guardar nada:

```bash
docker compose exec api python -m app.cli rebuild-search-index
```

### Con asistente de IA

El modelo local pide un equipo potente, mejor con tarjeta gráfica. En uno modesto, usa un
proveedor externo (apartado siguiente).

```bash
docker compose --profile ia up -d
docker compose exec ollama ollama pull qwen2.5:3b-instruct
```

Después, pon `LLM_ENABLED=true` en `.env` y reinicia. Con `false`, la aplicación
funciona igual salvo el chat del asistente.

### IA con un proveedor externo

El diseño admite OpenAI, Anthropic, Gemini y NVIDIA. Las claves van en `.env`; el
proveedor y el modelo los elegirá el administrador en el panel. El asistente llega en
la Fase 2: hasta entonces estas variables no tienen efecto.

Al usarla, la conversación y fragmentos de documentos salen del equipo, y el consumo de
todos los usuarios se carga a tu cuenta. Lee antes
[`docs/adr/0011-proveedores-externos-de-ia.md`](docs/adr/0011-proveedores-externos-de-ia.md).

### Desarrollo local sin contenedores

Copia `.env.example` como `.env` y pon tu clave en `SECRET_KEY`. Las órdenes sirven también
en PowerShell.

```bash
cd backend
uv sync --all-extras
uv run alembic upgrade head
uv run python -m app.cli create-admin
uv run uvicorn app.main:create_app --factory --no-access-log --reload --app-dir src
```

En otro terminal, con Node 24:

```bash
cd frontend
npm ci
npm run dev
```

Si cambia la API, `npm run api-types` vuelve a generar los tipos que usa la web.

Los recorridos completos se hacen con un navegador contra una instalación en marcha. **Crean talleres
y cuentas: nunca contra la tuya.** Sin `E2E_CHANNEL`, usan el que instala
`npx playwright install chromium`. En PowerShell, cada variable se pone antes, con `$env:`.

```bash
E2E_BASE_URL=http://127.0.0.1:8080 E2E_CHANNEL=chrome \
E2E_USERNAME=<administrador> E2E_PASSWORD=<contraseña> npm run e2e
```

Los manuales de uso y de administración están en `docs/manual/`. `npm run manual`, con esas mismas
variables, hace las capturas y deja los PDF en `frontend/public/`, de donde los abre la web. Se guardan en
git: al construir la imagen no hay una aplicación en marcha a la que hacerle capturas. **También crea
talleres inventados: nunca contra tu instalación.** Si solo cambia el texto, las capturas que ya hay
sirven: `npm run manual -- --project=pdf --no-deps`.

La documentación interactiva de la API está en `http://localhost:8000/api/docs`, solo en
desarrollo.

---

## Almacenamiento y copias de seguridad

Los ficheros viven en `STORAGE_ROOT` y se referencian con rutas relativas, así que
puedes mover el almacén a un disco externo cambiando esa variable, sin migrar nada.
Cada día, a la hora de `BACKUP_HOUR` en la zona de `TZ`, el servicio `copias` copia la base de
datos y los documentos en `BACKUP_TARGET_PATH`, sin parar nada. Guarda las de la última semana y
una de la anterior (ADR-0024). Desde la web, en «Administración», se ven, se hace una cuando se
quiere, se vuelve a cualquiera de ellas y se exportan cifradas con `BACKUP_ENCRYPTION_KEY`, para
guardarlas fuera del servidor e importarlas después. El manual de administración cuenta cómo guardar
la clave y cómo abrir lo exportado sin la aplicación. Después llegará subirlas solas, cifradas, a
un servicio S3 o SFTP que se elige desde la web (ADR-0025).

## Acceso desde el móvil y desde fuera de casa

La web solo escucha en el propio servidor. Los demás equipos entran por HTTPS a través de
[Tailscale](https://tailscale.com), una red privada gratuita para uso no comercial. Va en su propio
contenedor: quien reciba la invitación llega a la aplicación y a nada más del servidor. El porqué
está en `docs/adr/0015-acceso-remoto-con-tailscale.md` y `docs/adr/0029-tailscale-en-un-contenedor.md`.

1. En la consola de Tailscale, apartado DNS, activa **MagicDNS** y **HTTPS Certificates**.
2. Pídelo en `.env`, con un nombre neutro: queda en un registro público de certificados.

   ```bash
   sed -i '/COMPOSE_PROFILES=/d; /^TAILSCALE_HOSTNAME=/d' .env
   echo COMPOSE_PROFILES=tailscale >> .env
   echo TAILSCALE_HOSTNAME=garaje >> .env
   ```

3. En la consola, en **Settings › Keys**, crea una clave con **Generate auth key**, sin marcar
   **Reusable**. Arráncalo con ella; no se guarda en ningún sitio, y Tailscale la anula al usarla:

   ```bash
   read -rsp "Clave: " TS_AUTHKEY; echo
   TS_AUTHKEY=$TS_AUTHKEY docker compose up -d tailscale
   unset TS_AUTHKEY
   docker compose exec tailscale tailscale serve status   # la dirección https://...ts.net
   ```

4. En **Machines**, elige **Disable key expiry** en ese equipo, o dejará de funcionar a los seis
   meses. Después, con **Share**, compártelo **solo a él** con cada persona. Instalará Tailscale,
   aceptará la invitación y abrirá esa dirección.

**No uses `tailscale funnel`**: abriría la aplicación a todo internet.

Mientras no tengas Tailscale, puedes abrir la web a tu red local, cifrada con un certificado creado en
el servidor. Cada navegador avisará la primera vez. Se hace con una orden, y la dirección del servidor en
tu red:

```bash
bash scripts/abrir-red-local.sh 192.168.1.50
```

Cuándo conviene y qué límites tiene está en `docs/adr/0022-entrar-desde-la-red-local.md`. No abras nunca
ese puerto en el router.

---

## Comandos

```bash
make test        # tests con cobertura
make lint        # ruff + mypy + import-linter
make migrate     # aplicar migraciones
make docker-check  # comprobar el despliegue, en una copia limpia
make backup      # copia de seguridad manual (a partir de E11)
```

## Convenciones

Conventional Commits · `main` estable con ramas `feat/*` y `fix/*` · cobertura
mínima del 70 % (100 % en el dominio) · funciones ≤ 40 líneas, ficheros ≤ 400,
complejidad ≤ 10.

## Talleres y datos personales

Cada taller ve solo lo suyo: clientes, coches, anotaciones y documentos. **Lo que subes es
privado de tu taller** hasta que eliges «Compartir con la comunidad». Antes de compartir,
comprueba que el documento no tiene datos de clientes.

De cada cliente se guarda lo mínimo: nombre o alias, teléfono opcional y notas. Quien
administra el servidor puede leer la base de datos y las copias de seguridad, que incluyen
todos los talleres; díselo a quienes la usen.

Está pensada para aficionados. Antes de usarla con un taller que cobre por su trabajo, lee
[`docs/adr/0013-datos-de-clientes.md`](docs/adr/0013-datos-de-clientes.md).

## Licencia

Uso privado. Sin licencia de distribución.
