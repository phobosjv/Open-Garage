# ADR-0012 — Varios talleres aislados en una sola instalación

- **Estado:** aceptado; sustituido parcialmente por ADR-0014 (visibilidad de los documentos)
  y por ADR-0016 (contraseñas de los responsables y nombres de usuario)
- **Fecha:** 2026-12-22
- **Sustituye parcialmente a:** ADR-0009, solo en los roles y en que todos los usuarios
  lo ven todo
- **Reglas relacionadas:** `WKS-R001`–`WKS-R005`, `DOC-R005`, `DOC-R006`, `SEC-R003`,
  `TEST-R010`

## Contexto

El diseño inicial tenía un único espacio compartido. El propietario quiere que varios
aficionados usen la aplicación, cada uno con su taller, sus clientes y sus coches, sin
que unos vean lo de otros. La documentación técnica sí debe ser común.

Se decide antes de crear la primera tabla: añadir el aislamiento más tarde obligaría a
rehacer el esquema, los repositorios y la búsqueda.

## Alternativas consideradas

### A — Una instalación por taller
Ventajas: aislamiento total y casi sin código nuevo.
Inconvenientes: varias aplicaciones que mantener, y la documentación duplicada, cuando
se quiere común.

### B — Una aplicación, con cada dato privado marcado con su taller
Ventajas: un solo mantenimiento y documentación compartida de forma natural.
Inconvenientes: un filtro olvidado mostraría datos de otro taller.

### C — Una aplicación, con una base de datos por taller
Ventajas: aislamiento más fuerte y copias separadas.
Inconvenientes: migraciones sobre N bases y consultas que cruzan la base común con la
de cada taller.

## Decisión

**Opción B.** El riesgo del filtro olvidado se trata en el diseño, no con disciplina:

- El taller se toma **siempre de la sesión**, nunca de un parámetro de la petición
  (`WKS-R002`).
- Los repositorios de datos privados exigen el taller como argumento obligatorio
  (`WKS-R003`).
- Cada repositorio privado pasa una prueba de aislamiento con dos talleres
  (`TEST-R010`).

### Qué es privado y qué es común

| Privado de cada taller | Común a toda la instalación |
|---|---|
| Clientes | Documentos encontrados en internet o subidos |
| Coches concretos, con alias, matrícula y VIN | Modelos de vehículo |
| Anotaciones, también las escritas sobre un documento común | Categorías |
| Vínculos entre un documento y un coche concreto | Códigos OBD2 |
| Intervenciones (Fase 2) | |

### Roles

| Rol | Puede |
|---|---|
| `admin` | Administrar la instalación: talleres, taxonomía, fuentes, copias, IA |
| `owner` | Llevar su taller y crear las cuentas de su taller |
| `user` | Trabajar en su taller: consultar, subir, anotar, clientes y coches |

Cada cuenta pertenece a un solo taller. El `admin` también tiene el suyo, y su rol no le
da acceso desde la aplicación a los datos privados de los demás.

El taller vive en el contexto `identity`: es parte de quién es el usuario y no justifica
un contexto propio.

## Consecuencias

**Positivas**
- Un manual subido por un taller sirve a todos, sin duplicarlo.
- Añadir un taller es crear un registro.

**Negativas y deuda aceptada**
- Toda tabla privada lleva `workshop_id`, y cada repositorio privado, su prueba.
- El aislamiento es **entre usuarios de la aplicación**. Quien administra el servidor
  puede leer la base de datos y las copias de seguridad, que incluyen todos los talleres.
  Hay que decírselo a quienes la usen.
- Las anotaciones no pueden mezclarse en el índice común de documentos: necesitan su
  propio índice filtrado por taller.

**Riesgo asociado a la documentación común**
Al subir un fichero lo ven todos los talleres. Una foto o una factura con datos de un
cliente quedaría a la vista de los demás, así que la interfaz lo avisa **antes** de subir
(`DOC-R005`).

Además, los documentos dejan de ser de uso exclusivo del propietario: se comparten entre
varias personas. Eso puede cambiar su situación respecto a los derechos de autor. El
propietario conoce este punto y decide compartirlos dentro de la instalación. La
aplicación no los publica fuera de ella.

**Pendiente de decidir en las specs**
- E5: si se puede marcar un fichero como privado del taller, y quién puede editar o
  borrar un documento común.

**Cuándo reconsiderar**
- Si algún taller necesita su propia copia de seguridad o llevarse sus datos a otra
  instalación.
