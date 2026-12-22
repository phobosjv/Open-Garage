# ADR-0013 — Datos mínimos de clientes, privados de cada taller

- **Estado:** aceptado
- **Fecha:** 2026-12-22
- **Reglas relacionadas:** `CUS-R001`–`CUS-R004`, `VEH-R004`, `DATA-R002`, `DATA-R011`,
  `DATA-R013`, `DATA-R014`. Deroga `DATA-R001`

## Contexto

`DATA-R001` prohibía guardar datos de clientes para no tratar datos personales. El
propietario quiere que cada taller dé de alta a sus clientes o amigos con sus coches.
Los talleres son de **aficionados**: no son negocios.

## Alternativas consideradas

### A — Mantener la prohibición y usar solo el alias del coche
Ventajas: no se guardan datos personales de forma estructurada.
Inconvenientes: no cumple el requisito, y los datos acabarían en las notas.

### B — Ficha mínima con campos cerrados
Ventajas: cubre la necesidad con lo imprescindible, y se sabe qué datos hay y dónde.
Inconvenientes: hay que protegerlos y poder borrarlos.

### C — Ficha completa (DNI, dirección, correo, facturación)
Ventajas: serviría para un negocio.
Inconvenientes: datos que un aficionado no necesita, con más riesgo si se filtran.

## Decisión

**Opción B.** La lista de campos es cerrada (`CUS-R001`):

| Entidad | Campo | Obligatorio |
|---|---|---|
| Cliente | Nombre o alias | Sí |
| Cliente | Teléfono | No |
| Cliente | Notas | No |
| Coche | Matrícula | No |

- Son privados del taller (ADR-0012).
- No aparecen en logs, en nombres de fichero ni en documentos comunes (`DATA-R002`,
  `DATA-R013`).
- Nunca se envían a una IA externa (`DATA-R011`).
- Al borrar un cliente, sus datos se eliminan de forma definitiva (`DATA-R014`), a
  diferencia del borrado lógico de los documentos.
- Los clientes no tienen acceso a la aplicación (`CUS-R004`).

Se crea el contexto `customers`. `vehicles` guarda solo el identificador del cliente, sin
importar nada de ese contexto (`ARCH-R002`).

## Consecuencias

**Positivas**
- Los datos personales están en sitios conocidos, y no repartidos por notas.

**Negativas y deuda aceptada**
- Las copias de seguridad contienen datos personales: deben guardarse en un sitio de
  confianza. Un cliente borrado sigue en las copias antiguas hasta que se renuevan.
- ADR-0008 suponía que no había datos de clientes. Ahora los hay, así que un túnel
  público es más arriesgado y la red privada gana peso como vía de acceso remoto.

**Situación legal**
El RGPD no se aplica a lo que una persona hace en una actividad exclusivamente personal
o doméstica, sin relación con una actividad profesional o comercial. Dos límites:

- Si algún taller cobra o trabaja como negocio, deja de estar en ese caso.
- El considerando 18 mantiene el Reglamento para quien **proporciona los medios** para
  tratar esos datos. No está claro cómo afecta a un particular que aloja, sin cobrar, los
  datos de unos conocidos.

Esto no es asesoramiento jurídico. Fuentes: <https://gdpr-text.com/es/read/recital-18> ·
<https://www.aepd.es/preguntas-frecuentes/0-conceptos-basicos/FAQ-0012-sobre-datos-personales-tratados-por-un-particular-en-actividades-privadas>

**Pendiente de decidir en las specs**
- Clientes (E18): qué ocurre con los coches de un cliente al borrarlo.

**Cuándo reconsiderar**
- Antes de dar de alta un taller que cobre por su trabajo.
- Antes de añadir cualquier campo a la ficha de cliente.
