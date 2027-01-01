# CLAUDE.md — Punto de entrada obligatorio para agentes de IA

> **Si eres un agente, lee este fichero antes de cualquier otra cosa.**
> No escribas una sola línea de código hasta haberlo leído entero y haber emitido
> el bloque de respuesta obligatorio de la sección 10.

---

## 1. Tabla de parámetros del proyecto

| Parámetro | Valor |
|---|---|
| Nombre | Open Garage |
| Descripción | Repositorio local de documentación técnica de automoción, con búsqueda, indexación y disponibilidad offline |
| Tipo de proyecto | Aplicación web privada autoalojada (PWA + API) |
| Dominio | Automoción / gestión documental técnica |
| Lenguaje principal | Python 3.12 |
| Lenguajes secundarios | TypeScript, SQL |
| Framework | FastAPI (backend) · React 18 + Vite (frontend) |
| Base de datos | SQLite (WAL) + FTS5 · sqlite-vec en Fase 2 |
| Patrón arquitectónico | Monolito modular hexagonal + Clean Architecture + worker asíncrono |
| Gestor de paquetes | `uv` (backend) · `npm` (frontend) |
| Runtime / versión | Python 3.12 · Node 24 |
| Framework de tests | pytest · Vitest · Playwright |
| Linter / formateador | ruff · ESLint + Prettier |
| Type checker | mypy · tsc |
| CI/CD | GitHub Actions |
| Cobertura mínima | 70 % global · 100 % en `domain/` |
| Máx. líneas por función | 40 |
| Máx. líneas por fichero | 400 |
| Complejidad ciclomática | ≤ 10 |
| Convención de commits | Conventional Commits |
| Estrategia de ramas | `main` + `feat/*`, `fix/*` |
| Stakeholder técnico | Propietario de la instalación (administrador) |
| URL de documentación | `docs/` de este repositorio |

> Cualquier parámetro ausente se considera **"No especificado"**. Si una decisión
> depende de él, **pregunta antes de asumir**. Ver `PARAMETROS.md`.

---

## 2. Contexto del proyecto

Taller mecánico pequeño (turismos, motos y furgonetas desde 1980). La documentación
técnica está dispersa en internet, en fuentes heterogéneas y de disponibilidad
incierta. Esta aplicación centraliza esa documentación en un repositorio local,
la organiza por vehículo y categoría, la indexa para poder buscarla, y la sirve
sin depender de conexión a internet.

Se ejecuta con Docker en cualquier equipo; hoy, en un servidor doméstico de 4 GB compartido con
otros proyectos (ADR-0017), en red local. La usan el propietario y un pequeño grupo de
aficionados, **cada uno con su taller aislado** (ADR-0012). Todo es privado del taller, también
lo que se sube, salvo los documentos que alguien comparte con la comunidad (ADR-0014).

### Objetivos

1. Centralizar y no volver a perder documentación técnica.
2. Encontrar el documento correcto en segundos, con filtros estrictos y, si hacen
   falta, con búsqueda de texto completo dentro de los PDFs.
3. Funcionar **sin internet** y **sin IA**.
4. Permitir, como mejora opcional, un asistente con un modelo local si el equipo puede
   con él o, si se activa, con un proveedor externo (ADR-0011, ADR-0017).

### Fuera de alcance (MVP)

Registro de intervenciones · asistente IA · transcripción de vídeos · búsqueda
heurística de fuentes libres. Todo ello es Fase 2 y está diseñado, no implementado.

---

## 3. Principios arquitectónicos (doctrina)

> **La IA no impone la arquitectura en solitario: propone opciones, las compara
> con criterio y ayuda a elegir. Una vez la decisión es conjunta y queda definida,
> la IA ejecuta sobre ella y no la altera de forma unilateral.**

- Primero consultor y arquitecto; después generador de código.
- Toda desviación de la arquitectura acordada se propone explícitamente y se
  registra como ADR. Nunca se aplica en silencio.
- **Regla anti-sobreingeniería**: cada patrón debe justificar su valor *en este
  proyecto*. Si no lo justifica, no se aplica.
- **Código aburrido y previsible > código brillante.**

Patrones aplicados y su justificación aquí:

| Patrón | Por qué en este proyecto |
|---|---|
| Hexagonal (Ports & Adapters) | Es lo que hace que la IA, el OCR y las fuentes externas sean genuinamente opcionales y sustituibles |
| Clean Architecture | El dominio (vehículo, documento, taxonomía) sobrevive a cambios de FastAPI o SQLite |
| DDD táctico ligero | Entidades y reglas con nombre del negocio; sin agregados ceremoniales |
| Eventos de dominio in-process | Desacopla la subida de un documento de su preparación sin introducir un broker |
| Twelve-Factor | Configuración por entorno; build/release/run separados |

Patrones **deliberadamente excluidos**: microservicios, message broker externo,
event sourcing, Kubernetes, CQRS con almacenes separados. Desproporcionados para
un usuario, un servidor doméstico y unos miles de documentos.

---

## 4. Estructura de carpetas

```
taller-docs/
├── CLAUDE.md · AGENTS.md · PARAMETROS.md · README.md
├── docker-compose.yml · .env.example · .editorconfig · .gitignore
├── scripts/                # comprobación con Docker, la que ejecuta la CI, y abrir la web a la red local
├── tailscale/              # lo que publica el contenedor de Tailscale en la red privada (ADR-0029)
├── .agents/rules/          # Reglas detalladas con ID
├── docs/
│   ├── specs/              # Especificaciones, contratos y tests de aceptación por módulo
│   ├── adr/                # Architecture Decision Records
│   ├── manual/             # Manuales de uso y de administración, de los que salen los PDF
│   └── governance/         # Política de IA, model cards, gobierno del dato
├── backend/
│   ├── alembic/
│   ├── src/app/
│   │   ├── main.py · cli.py · config.py · container.py · container_<ctx>.py
│   │   ├── shared/         # errores, eventos, tipos comunes
│   │   ├── platform/       # db, migraciones, auditoría, http, sesión, estado, filestore, ocr, llm, logging
│   │   ├── contexts/<ctx>/{domain,application,ports,adapters}
│   │   ├── worker/         # poller de cola + handlers
│   │   └── backup_service/ # copias de seguridad: a su hora y lo que pide la web (ADR-0024)
│   ├── tests/{unit,integration,contract,e2e}
│   └── tools/              # preparación de datos de partida, fuera de la imagen: el catálogo de códigos de avería (ADR-0030)
└── frontend/
    ├── e2e/                    # recorridos completos con Playwright
    ├── public/manifest.webmanifest
    └── src/{app,features,components,lib}
```

---

## 5. Capas y regla de dependencia

`adapters → application → domain`. Las dependencias apuntan **siempre hacia dentro**.

- `domain/` — entidades, objetos valor, reglas e invariantes. **Sin imports de
  frameworks.** Nada de `sqlalchemy`, `fastapi`, `httpx`, `pydantic` de request.
- `application/` — casos de uso. Define los **puertos** (interfaces abstractas).
- `ports/` — contratos de entrada/salida del contexto.
- `adapters/` — implementaciones concretas: HTTP, repositorios, clientes externos.

Composición e inyección explícita en `container.py` y, si no cabe, en
`container_<contexto>.py`, que `Container` hereda (`ARCH-R005`). Sin service locator ni
singletons ocultos.

**`ARCH-R001`** — Un import de framework dentro de `domain/` rompe el build
(verificado por `import-linter` en CI).
**`ARCH-R002`** — Un contexto no importa el `domain/` ni los `adapters/` de otro
contexto. Se comunican por casos de uso públicos o por eventos de dominio.
**`ARCH-R003`** — Todo recurso externo (BD, disco, OCR, LLM, HTTP saliente) se
consume a través de un puerto. Nunca directamente desde un caso de uso.
**`ARCH-R004`** — El worker no comparte proceso con la API. Se comunica por la
tabla de cola.

---

## 6. Bounded contexts

| Contexto | Responsabilidad |
|---|---|
| `identity` | Talleres, cuentas, sesión, roles `admin` / `owner` / `user` |
| `taxonomy` | Árbol de categorías: semilla del sistema + ampliación por admin |
| `vehicles` | `VehicleModel` (genérico) y `VehicleUnit` (unidad concreta) |
| `customers` | Clientes de cada taller, con datos mínimos (ADR-0013) |
| `documents` | Documento privado o compartido, fichero, texto extraído, versión en PDF, vínculos, deduplicación por hash, anotaciones, índice FTS5 y búsqueda (ADR-0020) |
| `obd` | Catálogo de códigos de avería OBD2, genéricos y de marca, y las notas de cada taller sobre ellos (ADR-0030) |
| `sources` | Plugins de fuentes externas (NHTSA, heurística en F2) |
| `jobs` | Cola de trabajos, estados, reintentos |
| `ops` | Backup, restauración, estado del sistema |
| `assistant` | RAG y chat sobre documentos — **Fase 2, opcional** |

---

## 7. Estándares de código y nomenclatura

- Python: `snake_case` para funciones y variables, `PascalCase` para clases,
  `UPPER_SNAKE` para constantes. Módulos en `snake_case`.
- TypeScript: `camelCase` para variables y funciones, `PascalCase` para
  componentes y tipos. Ficheros de componente en `PascalCase.tsx`.
- SQL: tablas en singular y `snake_case` (`vehicle_model`, `document_link`).
- El **dominio se nombra en el idioma del negocio**; el código, en inglés.
  `VehicleUnit`, `EngineCode`, `Category`. Los textos de interfaz, en español.
- Tipado estático obligatorio en firmas públicas. `Any` requiere justificación
  en comentario.
- Sin comentarios que expliquen *qué* hace el código; sí los que expliquen *por qué*.
- Errores de dominio como excepciones propias en `shared/errors.py`, nunca
  `Exception` genérica ni códigos de error numéricos.

---

## 8. Reglas de dominio, persistencia y API

### Dominio

| ID | Regla |
|---|---|
| `VEH-R001` | Un `VehicleUnit` siempre pertenece a un `VehicleModel`. |
| `VEH-R002` | El VIN es opcional; si se informa, es único dentro del taller y se valida (17 caracteres, sin I/O/Q). |
| `VEH-R003` | Un `VehicleModel` se identifica por marca + modelo + rango de años + motorización (cilindrada y potencia, o `engine_code` si se conoce). |
| `VEH-R004` | La matrícula es opcional y privada del taller. |
| `VEH-R005` | Los modelos son comunes a todos los talleres. Cualquier cuenta los consulta y los crea; solo el `admin` los corrige y los borra. |
| `VEH-R006` | No hay dos modelos iguales, ni una marca escrita de dos formas. No cuentan las mayúsculas, las tildes, los espacios ni los signos, salvo el `+`. |
| `VEH-R007` | Un modelo con coches o documentos solo se borra si se elige otro para ellos. El borrado es definitivo. |
| `VEH-R008` | Un coche se archiva, conserva sus datos y se puede recuperar. Solo el responsable del taller lo elimina para siempre, y solo si ya está archivado. |
| `VEH-R009` | Un coche puede tener una foto de portada, privada de su taller. La pone, la cambia y la quita cualquier cuenta del taller. |
| `VEH-R010` | La foto de portada se guarda reducida, en proporción 4:3 y sin la ubicación ni los demás datos que le añade el móvil. No se conserva la original. |
| `DOC-R001` | Todo documento tiene **categoría obligatoria**. No se admite "sin clasificar". |
| `DOC-R002` | Un documento dice para qué coches sirve: todos (general), o las marcas, los modelos y las unidades a los que se vincula. Se elige al subirlo. |
| `DOC-R003` | La deduplicación es por `sha256`. Ante duplicado se avisa y se ofrece vincular, no duplicar. |
| `DOC-R004` | Un documento es consultable y descargable desde que se sube, aunque su indexación esté pendiente. |
| `DOC-R005` | Lo que sube una persona es **privado de su taller**. Compartirlo con la comunidad es una acción explícita, documento a documento y con confirmación (ADR-0014). |
| `DOC-R006` | Las anotaciones son privadas del taller, también las escritas sobre un documento compartido. Se buscan en un índice propio, filtrado por taller. |
| `DOC-R007` | Lo que la aplicación descarga por sí misma de internet es compartido. |
| `DOC-R008` | De un duplicado solo se avisa si el original es del propio taller o está compartido. El fichero físico se borra cuando ningún documento lo usa. |
| `DOC-R009` | El tamaño máximo de un documento lo ajusta el `admin` desde la web, y vale para todos los talleres. |
| `DOC-R010` | Solo el responsable del taller comparte un documento y deja de compartirlo. Al retirarlo, los demás dejan de verlo. Sus anotaciones y vínculos se guardan y vuelven si se comparte otra vez. |
| `DOC-R011` | Los datos de un documento compartido los corrigen su taller y el `admin`. |
| `DOC-R012` | Un documento se borra enviándolo a la papelera de su taller, y se puede recuperar. Solo el responsable lo elimina para siempre, y solo desde ahí. Uno compartido hay que dejar de compartirlo antes. |
| `DOC-R013` | Al eliminar un coche, van a la papelera los documentos privados que solo eran suyos. |
| `DOC-R014` | Se admiten PDF, fotos (JPG, PNG y WebP), texto (TXT), Word (`.docx`) y Excel (`.xlsx`), sin macros. |
| `DOC-R015` | Una anotación es un texto con página opcional. La modifica quien la escribió. La borran esa persona y el responsable del taller. |
| `DOC-R016` | Una foto compartida llega a los demás talleres sin la ubicación ni los demás datos que le añade el móvil. |
| `DOC-R017` | Un documento puede llevar dos fechas, las dos opcionales: la suya («Fecha») y la de cuando caduca o toca la siguiente («Caduca»). La segunda no es anterior a la primera. |
| `DOC-R018` | Se avisa de lo que caduca en los próximos 30 días y de lo que ya ha caducado. Solo a su taller y dentro de la aplicación: en el inicio, en la ficha del coche y en la del documento. |
| `DOC-R019` | Un aviso termina al quitar «Caduca», al enviar el documento a la papelera, o cuando cada uno de sus coches tiene otro documento del taller, de la misma categoría, que caduca más tarde. |
| `TAX-R001` | Las categorías del sistema (`is_system`) no se borran; se pueden renombrar y se les pueden colgar hijas. |
| `TAX-R002` | Borrar una categoría con documentos exige reasignarlos primero. |
| `TAX-R003` | El árbol de categorías es común a todos los talleres. Lo consulta cualquier cuenta y solo lo modifica el `admin`. |
| `TAX-R007` | Solo se borra una categoría vacía, sin subcategorías ni documentos. El borrado es definitivo. |
| `CUS-R001` | La ficha de cliente tiene una lista cerrada de campos: nombre o alias (obligatorio), teléfono y notas. Añadir uno exige un ADR. |
| `CUS-R002` | Un coche tiene como mucho un cliente, y puede no tener ninguno. |
| `CUS-R003` | Cliente y coche vinculados pertenecen siempre al mismo taller. |
| `CUS-R004` | Los clientes no tienen acceso a la aplicación. |
| `CUS-R005` | Cualquier cuenta del taller crea y modifica clientes. Solo el responsable los borra. |
| `CUS-R006` | Al borrar un cliente, sus coches se quedan en el taller, sin cliente. |
| `OBD-R001` | El catálogo de códigos de avería es común a todos los talleres. Lo consulta cualquier cuenta; solo el `admin` añade, corrige y borra códigos. |
| `OBD-R002` | Un código se identifica por el código y la marca. Los genéricos no llevan marca. No hay dos iguales, y la marca se compara como en `VEH-R006`. El código y la marca no se cambian. |
| `OBD-R003` | Cada código tiene título, y puede tener descripción, causas y síntomas. Se muestran en español. Una descripción aún sin traducir se muestra en inglés, avisándolo. |
| `OBD-R004` | Cada código dice de dónde salen sus textos y si son una traducción automática. Se conserva el original en inglés de lo traducido. |
| `OBD-R005` | Las versiones nuevas del catálogo solo cambian textos: no añaden ni quitan códigos, y no tocan los textos que ha corregido el `admin`. |
| `OBD-R006` | Borrar un código es definitivo. Las notas de los talleres sobre él se conservan, y vuelven si se crea otra vez con el mismo código y la misma marca. |
| `OBD-R007` | Las notas de un código son privadas del taller. Una nota es un texto. La modifica quien la escribió; la borran esa persona y el responsable del taller. Borrarla es definitivo. |
| `OBD-R008` | La ficha de un código muestra los documentos que lo mencionan, con el mismo filtro que la búsqueda (`WKS-R006`). |
| `OBD-R009` | Los códigos de Volkswagen valen también para Audi, Cupra, Seat y Skoda, y los de Peugeot, para Citroën, y lo dicen. Esas marcas pueden tener además códigos propios. |

### Aislamiento entre talleres (ADR-0012)

| ID | Regla |
|---|---|
| `WKS-R001` | Todo dato privado pertenece a un taller: `workshop_id` obligatorio en su tabla. |
| `WKS-R002` | El taller se toma siempre de la sesión. Ningún parámetro de la petición puede elegirlo. |
| `WKS-R003` | Los repositorios de datos privados exigen el taller como argumento obligatorio, sin valor por defecto. |
| `WKS-R004` | Pedir un dato de otro taller responde «no encontrado», igual que si no existiera. Los avisos de duplicado tampoco revelan que existe en otro taller. Excepción: el nombre de usuario, único en toda la instalación (`IDN-R002`). |
| `WKS-R005` | El rol `admin` no da acceso desde la aplicación a los datos privados de otros talleres. Excepciones: puede restablecer la contraseña de un `owner` (`IDN-R006`), y exportar, importar y restaurar copias de seguridad, que llevan todos los talleres (ADR-0024). Todo queda registrado. |
| `WKS-R006` | Búsqueda, exploración, visor, descarga y asistente aplican el mismo filtro de visibilidad: lo del propio taller más lo compartido. |

### Persistencia

| ID | Regla |
|---|---|
| `PERS-R001` | SQLite en modo WAL, con `busy_timeout` y `foreign_keys=ON`. |
| `PERS-R002` | Toda escritura se hace en transacciones cortas. El worker nunca mantiene una transacción abierta durante OCR. |
| `PERS-R003` | Los ficheros binarios **nunca** se guardan en la base de datos. |
| `PERS-R004` | Todo cambio de esquema pasa por una migración de Alembic. Nada de `create_all` en producción. Excepción: `estado.db`, la base aparte de las copias, cuyas tablas crea su adaptador con su versión de esquema (ADR-0024). |
| `PERS-R005` | Los repositorios devuelven entidades de dominio, no filas ni modelos ORM. |

### API

| ID | Regla |
|---|---|
| `API-R001` | El esquema OpenAPI es **fuente de verdad**. No se modifica un contrato existente sin autorización explícita. |
| `API-R002` | Rutas en plural y en inglés: `/api/v1/documents`, `/api/v1/vehicles`. |
| `API-R003` | Errores con formato uniforme: `{ "error": { "code", "message", "details" } }`. |
| `API-R004` | Paginación obligatoria en toda colección; sin `limit` ilimitado. |
| `API-R005` | La subida de ficheros valida tipo MIME real y tamaño máximo antes de escribir en disco. |

---

## 9. Reglas de seguridad y de datos

| ID | Regla |
|---|---|
| `SEC-R001` | Contraseñas con Argon2id. Nunca se registran, ni siquiera truncadas. |
| `SEC-R002` | Sesión en cookie `HttpOnly`, `SameSite=Lax`, `Secure` cuando se sirva por HTTPS. |
| `SEC-R003` | El `admin` crea los talleres y a sus responsables (`owner`); cada responsable crea las cuentas de su taller. Sin auto-registro abierto. |
| `SEC-R004` | Rate limiting en el login. |
| `SEC-R005` | Toda ruta salvo login, salud, y el nombre y el logo de la aplicación (ADR-0026) exige sesión válida. Las de administración exigen rol `admin`. |
| `SEC-R006` | Sin secretos en el repositorio. Solo `.env.example` con nombres y valores neutros. |
| `SEC-R007` | Desde fuera se entra solo por la red privada de Tailscale (ADR-0015). Nunca con `tailscale funnel` ni con otro túnel público. `SESSION_COOKIE_SECURE=true`. |
| `SEC-R008` | Las rutas de fichero se validan contra `STORAGE_ROOT`. Ningún parámetro de usuario construye una ruta directamente (path traversal). |
| `SEC-R014` | La IA externa está desactivada por defecto. Solo la activa el administrador, la interfaz avisa cuando se usa y **nunca** se pasa de local a externa de forma automática (ADR-0011). |
| `SEC-R015` | Las claves de API viven solo en `.env`. Nunca en la base de datos, los logs, las copias de seguridad, las respuestas de la API ni el navegador. El panel muestra si hay clave, no su valor. Excepción: los datos de acceso del destino de las copias, que el `admin` escribe en la web, viven en un fichero propio del servidor, con esas mismas garantías (ADR-0024, ADR-0025). |
| `FND-R004` | Todo error sale con el formato de `API-R003`. Un error inesperado devuelve un identificador de petición, nunca el detalle interno. |
| `FND-R005` | Los registros no incluyen los parámetros de la dirección, el cuerpo, las cookies ni las cabeceras de autenticación. |
| `SEA-R006` | Lo que se busca no se guarda, no aparece en los registros y no va en la dirección de la página. |
| `WEB-R003` | La web no pide nada a otros sitios: tampoco letras, iconos ni estadísticas. |
| `WEB-R004` | Lo que escribe una persona o contiene un documento se muestra siempre como texto, nunca como código de la página. |
| `FND-R006` | Solo se publica la web, y solo en el propio equipo. Quien administra la instalación puede abrirla también a su red local, siempre cifrada (ADR-0022). La API, el worker y Ollama no son accesibles desde la red. |
| `DATA-R002` | El VIN, la matrícula y los datos de clientes son sensibles: no aparecen en logs ni en nombres de fichero. |
| `DATA-R003` | Los ficheros se referencian con **ruta relativa** a `STORAGE_ROOT`, para poder mover el almacén a un disco externo sin migrar datos. |
| `DATA-R004` | *Lineage*: todo texto indexado registra su origen (`native` / `ocr`), el motor, su versión y la fecha. |
| `DATA-R005` | Retención: sin borrado automático. Borrado lógico y purga manual por administrador. Excepciones: `DATA-R014`, `TAX-R007`, `VEH-R007`, `VEH-R008`, `VEH-R009`, `DOC-R012`, `DOC-R015`, `OBD-R006`, `OBD-R007` y la rotación de copias de seguridad (`OPS-R002`). |
| `DATA-R006` | Deduplicación por `sha256`. Ante duplicado se avisa y se ofrece vincular, no duplicar. |
| `DATA-R011` | A un proveedor externo solo se envían la conversación y los fragmentos necesarios de documentos **compartidos**. Nunca documentos privados ni completos, VIN, matrícula, alias, anotaciones ni datos de clientes o usuarios. |
| `DATA-R012` | Los embeddings se generan siempre en local: hacerlo fuera enviaría todo el archivo documental. |
| `DATA-R013` | Los datos de clientes viven solo en su ficha, en la matrícula del coche y en documentos privados del taller. Nunca en documentos compartidos ni en categorías. |
| `DATA-R014` | Borrar un cliente elimina sus datos de forma definitiva. Es una excepción a `DATA-R005`. |

Clasificación: público (taxonomía, códigos OBD2), interno (documentos compartidos), privado
del taller (documentos no compartidos, coches, anotaciones, notas de los códigos de avería, clientes), sensible (hash de contraseña, sesión, VIN,
matrícula, datos de clientes, claves de API). Lista completa en
`.agents/rules/05_data_rules.md`.

---

## 10. Reglas para la generación automática de código

### 10.1. Bloque de respuesta obligatorio

Antes de escribir cualquier código, fichero o cambio significativo, responde
siempre con este bloque:

```
Spec / contexto usado:
- <documentos, decisiones o requisitos en los que me apoyo>

Reglas aplicadas:
- <IDs de reglas, ej. DOC-R001, ARCH-R003>

Archivos que voy a crear/modificar:
- <lista cerrada y explícita (whitelist)>

Suposiciones que hago:
- <cualquier suposición, o "ninguna">

Preguntas pendientes:
- <si las hay, NO continúes hasta resolverlas; si no, "ninguna">
```

### 10.2. Orden de resolución de dudas

1. Lo ya definido (specs, decisiones, contexto de la conversación).
2. Precedentes coherentes ya establecidos en el proyecto.
3. Los ADRs de `docs/adr/`.
4. **Preguntar.** Correcto cuando 1, 2 y 3 no responden.

Nunca rellenes el hueco con una suposición no marcada como tal.

### 10.3. Reglas globales innegociables

1. No inventes requisitos que no se hayan definido.
2. Si falta información, pregunta antes de asumir.
3. Respeta la arquitectura acordada; toda desviación se explicita y se justifica.
4. Los contratos (APIs, interfaces, esquemas) son fuente de verdad.
5. **Los tests no se tocan para que pasen**: la implementación se adapta a los tests.
6. **Whitelist de ficheros**: solo tocas los que has listado. Si hace falta más, párate y pregunta.
7. Las prohibiciones explícitas obligan tanto como las instrucciones positivas.
8. Respeta los umbrales de calidad de la sección 12.
9. Código aburrido > código brillante.
10. Nunca uses datos sensibles, claves, secretos ni PII reales en código, tests, fixtures o logs.

### 10.4. Slices finos

Una petición = una unidad de trabajo (una capa, un módulo, una función). Tras
cada incremento, espera revisión antes de continuar.

### 10.5. Reglas vivas

Si durante el desarrollo se establece una norma nueva, la incorporas al fichero
adecuado de `.agents/rules/`, le asignas un **ID estable** (`<AMBITO>-R0NN`), la
reflejas aquí si es global, y la haces cumplir desde ese momento. Si entra en
conflicto con una regla existente, **no la apliques en silencio**: avisa, explica
el conflicto y propón cómo resolverlo.

---

## 11. Testing, documentación y Git

### Testing

| ID | Regla |
|---|---|
| `TEST-R001` | Los tests no se modifican para que pasen. |
| `TEST-R002` | Cada módulo aporta `<modulo>_contracts.md` y `<modulo>_acceptance_tests.md` en `docs/specs/`. |
| `TEST-R003` | El dominio se prueba sin BD, sin disco y sin red. |
| `TEST-R004` | Los tests de integración usan SQLite real y temporal, no mocks del repositorio. |
| `TEST-R005` | Todo adaptador de un puerto pasa la misma suite de contrato que los demás. |
| `TEST-R010` | Todo repositorio de datos privados tiene una prueba de aislamiento con dos talleres: ninguno puede leer, buscar, modificar ni borrar lo del otro. |

### Documentación (Documentation as Code)

| ID | Regla |
|---|---|
| `DOCS-R001` | Un cambio de decisión, contrato o regla actualiza su documento **en el mismo cambio**. Documentación desactualizada es deuda técnica. |
| `DOCS-R002` | Los ADRs no se editan retroactivamente: se crea uno nuevo que sustituye al anterior. |
| `DOCS-R003` | Un cambio en lo que una persona ve o hace en la web actualiza el manual que lo cuenta, el de uso o el de administración (`docs/manual/`), **en el mismo cambio**, y se vuelve a generar su PDF. Igual con un cambio en cómo se instala, se actualiza o se cuida el servidor. |

### Git

| ID | Regla |
|---|---|
| `GIT-R001` | Conventional Commits: `feat:`, `fix:`, `docs:`, `refactor:`, `test:`, `chore:`. |
| `GIT-R002` | `main` siempre desplegable. El trabajo va en `feat/*` o `fix/*`. |
| `GIT-R003` | Nunca se commitean `.env`, `data/`, ni artefactos de build. |
| `GIT-R004` | Un commit = un cambio coherente. Nada de "varios arreglos". |

### Pull Request

Descripción con el porqué · IDs de reglas afectadas · ADR si cambia una decisión ·
capturas si toca interfaz · CI en verde · Definition of Done cumplida.

---

## 12. Métricas de calidad (umbrales)

| Métrica | Umbral |
|---|---|
| Cobertura mínima | 70 % global · 100 % en `domain/` |
| Líneas por función | ≤ 40 |
| Líneas por fichero | ≤ 400 |
| Complejidad ciclomática | ≤ 10 |
| Imports de framework en `domain/` | 0 |

---

## 13. Definition of Done

Una unidad de trabajo está terminada cuando:

- [ ] Cumple la especificación y las reglas con ID que la gobiernan.
- [ ] Respeta la regla de dependencia (`ARCH-R001`, `ARCH-R002`).
- [ ] Tiene tests unitarios y, si cruza una frontera, de integración.
- [ ] `ruff`, `mypy` e `import-linter` pasan en verde.
- [ ] Cumple los umbrales de la sección 12.
- [ ] La documentación afectada está actualizada (`DOCS-R001`).
- [ ] Si cambia lo que se ve en la web o cómo se lleva el servidor, su manual lo cuenta (`DOCS-R003`).
- [ ] Si cambia una decisión arquitectónica, existe su ADR.
- [ ] Sin secretos, sin PII, sin datos reales en tests ni fixtures.
- [ ] Funciona con `LLM_ENABLED=false` y sin conexión a internet.
- [ ] Si toca datos privados, pasa la prueba de aislamiento entre talleres (`TEST-R010`).

## 14. Checklist para nuevas funcionalidades

- [ ] ¿Existe la spec en `docs/specs/`? Si no, se redacta antes.
- [ ] ¿A qué contexto pertenece? ¿Necesita uno nuevo (requiere ADR)?
- [ ] ¿Qué reglas con ID introduce o toca?
- [ ] ¿Sus datos son privados del taller o comunes?
- [ ] ¿Necesita puerto nuevo, migración, o trabajo en cola?
- [ ] ¿Degrada con elegancia sin IA y sin internet?
- [ ] ¿Cómo se prueba? Criterios de aceptación escritos antes del código.

## 15. Checklist para revisión de código

- [ ] ¿Las dependencias apuntan hacia dentro?
- [ ] ¿Hay lógica de negocio filtrada a un adaptador o a un router?
- [ ] ¿Los repositorios devuelven dominio, no ORM?
- [ ] ¿Los errores son de dominio y están traducidos correctamente en el borde HTTP?
- [ ] ¿Se registran datos sensibles en algún log?
- [ ] ¿Alguna consulta de datos privados olvida el taller, o lo toma de la petición?
- [ ] ¿Alguna ruta de fichero se construye con entrada del usuario sin validar?
- [ ] ¿Se han tocado tests para hacerlos pasar?
- [ ] ¿La documentación acompaña al cambio?

---

## 16. Recordatorio final

> **Trátame como a un colaborador junior muy productivo pero poco fiable.**
> Léeme dos veces antes de mergearme. Cualquier desviación de este fichero debe
> quedar explícita y justificada en el bloque de **Suposiciones** o de
> **Preguntas pendientes**.
