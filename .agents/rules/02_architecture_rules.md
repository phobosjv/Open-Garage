# 02 — Arquitectura

## Regla de dependencia

```
adapters  →  application  →  domain
```

Las dependencias apuntan **siempre hacia dentro**. Nunca al revés.

| ID | Regla |
|---|---|
| `ARCH-R001` | `domain/` no importa frameworks. Ni `sqlalchemy`, ni `fastapi`, ni `httpx`, ni `pydantic` de request. Verificado por `import-linter`; un incumplimiento rompe el build. |
| `ARCH-R002` | Un contexto no importa el `domain/` ni los `adapters/` de otro. Se comunican por casos de uso públicos o por eventos de dominio. |
| `ARCH-R003` | Todo recurso externo (BD, disco, OCR, LLM, HTTP saliente) se consume a través de un puerto. Nunca directamente desde un caso de uso. |
| `ARCH-R004` | El worker no comparte proceso con la API. Se comunican por la tabla de cola. |
| `ARCH-R005` | La composición e inyección de dependencias vive en `container.py`. Si no cabe, la de un contexto va en `container_<contexto>.py`, que `Container` hereda. Sin service locator ni singletons ocultos. |
| `ARCH-R006` | Los routers HTTP no contienen lógica de negocio: validan, delegan en un caso de uso y traducen el resultado. |
| `ARCH-R007` | Los repositorios devuelven **entidades de dominio**, no filas ni modelos ORM. |
| `ARCH-R008` | Toda funcionalidad opcional (IA, fuentes externas, OCR) degrada con elegancia: si el adaptador no está disponible, la aplicación sigue funcionando y lo informa. |
| `ARCH-R009` | Ninguna operación que pueda tardar más de dos segundos se ejecuta en el ciclo de petición HTTP. Va a la cola. |

## Estructura por contexto

```
contexts/<contexto>/
├── domain/         # entidades, objetos valor, reglas, eventos
├── application/    # casos de uso, orquestacion
├── ports/          # interfaces (contratos de entrada/salida)
└── adapters/       # http, persistencia, clientes externos
```

## Contextos

`identity` · `taxonomy` · `vehicles` · `customers` · `documents` · `obd` · `sources`
· `jobs` · `ops` · `assistant` (Fase 2)

Crear un contexto nuevo **exige un ADR**.

## Aislamiento entre talleres (ADR-0012)

| ID | Regla |
|---|---|
| `WKS-R001` | Todo dato privado pertenece a un taller: `workshop_id` obligatorio en su tabla. |
| `WKS-R002` | El taller se toma siempre de la sesión. Ningún parámetro de la petición puede elegirlo. |
| `WKS-R003` | Los repositorios de datos privados exigen el taller como argumento obligatorio, sin valor por defecto. |
| `WKS-R004` | Pedir un dato de otro taller responde «no encontrado», igual que si no existiera. Los avisos de duplicado tampoco revelan que existe en otro taller. Excepción: el nombre de usuario, único en toda la instalación (`IDN-R002`). |
| `WKS-R005` | El rol `admin` no da acceso desde la aplicación a los datos privados de otros talleres. Excepciones: puede restablecer la contraseña de un `owner` (`IDN-R006`), y exportar, importar y restaurar copias de seguridad, que llevan todos los talleres (ADR-0024). Todo queda registrado. |
| `WKS-R006` | Búsqueda, exploración, visor, descarga y asistente aplican el mismo filtro de visibilidad: lo del propio taller más lo compartido. |

**Privado:** clientes, coches concretos, documentos no compartidos, anotaciones, vínculos
entre documento y coche, notas de los códigos de avería e intervenciones (Fase 2). **Común:** documentos compartidos,
modelos de vehículo, categorías y códigos OBD2.

## Eventos de dominio

In-process, síncronos, sin broker. `documents` emite `DocumentIngested`; `jobs`
lo escucha y encola la extracción. El índice de búsqueda no va por eventos: lo mantiene
la base de datos al guardar el texto (ADR-0020). Un evento no
devuelve valor: si necesitas la respuesta, es una llamada, no un evento.

| ID | Regla |
|---|---|
| `ARCH-R010` | Un evento se atiende dentro de la transacción que lo emite: o se guarda todo, o nada. Quien lo atiende solo escribe en la base de datos. Lo que tarda va a la cola. |

## Excluido deliberadamente

Microservicios · message broker externo · event sourcing · Kubernetes · CQRS con
almacenes separados. Desproporcionados para un usuario, un servidor doméstico y unos miles
de documentos. Reconsiderarlo exige un ADR que sustituya al 0001.
