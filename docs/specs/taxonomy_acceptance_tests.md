# Criterios de aceptación — `taxonomy`

> Fuente de verdad de los tests (`TEST-R002`). Se escriben antes del código y no se
> modifican para que pasen (`TEST-R001`).

Salvo que se diga otra cosa, quien actúa es un `admin` y el árbol es el de partida.

## Camino feliz

### AC-001 — Árbol de partida
- **Dado** una instalación nueva, o una anterior recién actualizada
- **Cuando** cualquier cuenta consulta las categorías
- **Entonces** recibe las 10 principales y las 42 subcategorías de la spec, por orden
  alfabético y con cada subcategoría detrás de su principal.
- **Y** solo las principales son del sistema, con el mismo identificador en todas las
  instalaciones.

### AC-002 — Crear una subcategoría
- **Dado** la categoría «Distribución»
- **Cuando** se crea «Correas» dentro
- **Entonces** responde 201, y la ven las cuentas de todos los talleres.

### AC-003 — Crear una categoría principal
- **Dado** el árbol de partida
- **Cuando** se crea «Herramientas» sin indicar dónde
- **Entonces** queda en el primer nivel y no es del sistema.

### AC-004 — Renombrar una del sistema
- **Dado** la categoría del sistema «Climatización»
- **Cuando** se le cambia el nombre a «Aire y calefacción»
- **Entonces** conserva su identificador y sus subcategorías, y sigue siendo del sistema.

### AC-005 — Mover una categoría con lo que contiene
- **Dado** «Distribución», con «Correas» dentro
- **Cuando** se mueve a «Mantenimiento y revisiones»
- **Entonces** «Correas» va con ella, y en «Motor» no queda ninguna de las dos.

### AC-006 — Borrar una categoría vacía
- **Dado** una subcategoría de partida sin nada dentro
- **Cuando** se borra
- **Entonces** responde 204, desaparece del árbol y se puede volver a crear con el mismo
  nombre.

## Casos límite

### AC-101 — Nombres que parecen distintos
- **Dado** «Distribución» y «Lubricación» dentro de «Motor»
- **Cuando** se crea ahí «distribucion», « DISTRIBUCIÓN » o «Distribución.», o se le da uno
  de esos nombres a «Lubricación»
- **Entonces** responde 409 y el árbol no cambia.
- **Y** renombrar «Distribución» como «DISTRIBUCIÓN» responde 200: no choca consigo misma.

### AC-102 — El mismo nombre en otra rama
- **Dado** «Distribución» dentro de «Motor»
- **Cuando** se crea «Distribución» dentro de «Frenos»
- **Entonces** responde 201.

### AC-103 — Tres niveles como máximo
- **Dado** «Correas» dentro de «Distribución», que está dentro de «Motor»
- **Cuando** se crea algo dentro de «Correas»
- **Entonces** responde 422.
- **Y** también responde 422 mover «Distribución» dentro de otra subcategoría, porque
  «Correas» quedaría en el cuarto nivel.

### AC-104 — Mover una categoría dentro de sí misma
- **Dado** una categoría principal que no es del sistema, con una subcategoría
- **Cuando** se mueve dentro de sí misma o de su subcategoría
- **Entonces** responde 422 y el árbol no cambia.

### AC-105 — Renombrar y mover a la vez
- **Dado** «Sensores» en dos ramas
- **Cuando** se mueve una de ellas a la rama de la otra
- **Entonces** responde 409.
- **Y** si en la misma petición se le da otro nombre, responde 200.

### AC-106 — Repetir un cambio ya hecho
- **Dado** una categoría
- **Cuando** se le da el nombre y el lugar que ya tiene
- **Entonces** responde 200 y `audit_log` no guarda nada.

### AC-107 — Dos altas a la vez con el mismo nombre
- **Dado** dos peticiones simultáneas para crear «Correas» en el mismo lugar
- **Cuando** se atienden
- **Entonces** una responde 201, la otra 409, y existe una sola.

### AC-108 — Principales que empiezan igual
- **Dado** una principal nueva, «Motor eléctrico», con una subcategoría
- **Cuando** se consulta el árbol
- **Entonces** las de «Motor» siguen todas detrás de «Motor», y la nueva, detrás de «Motor
  eléctrico».

### AC-109 — El árbol por páginas
- **Dado** el árbol de partida, de 52 categorías
- **Cuando** se pide en páginas seguidas de 20
- **Entonces** al juntarlas sale el árbol entero, en orden y sin repetir ninguna.

### AC-110 — Pasar una subcategoría al primer nivel
- **Dado** «Encendido» dentro de «Sistema eléctrico y electrónica»
- **Cuando** se envía `parent_id` con `null`
- **Entonces** pasa a ser principal, y sigue sin ser del sistema.

### AC-111 — Borrar una categoría pasando sus documentos a otra
- **Dado** una categoría con documentos de dos talleres: privados, compartidos y en la papelera
- **Cuando** el `admin` la borra indicando otra en su lugar
- **Entonces** responde 204, y todos los documentos están en la otra y conservan lo demás.
- **Y** la respuesta no dice que hubiera documentos.

## Casos de error

### AC-201 — Rol insuficiente
- **Dado** una cuenta `user` y otra `owner`
- **Cuando** intentan crear, renombrar, mover o borrar una categoría
- **Entonces** responde 403 `permission_denied` y el árbol no cambia.

### AC-202 — Las del sistema no se mueven ni se borran
- **Dado** una categoría del sistema, incluso sin subcategorías
- **Cuando** se mueve o se borra
- **Entonces** responde 409 y el árbol no cambia.

### AC-203 — Borrar una categoría con subcategorías
- **Dado** «Distribución», con «Correas» dentro
- **Cuando** se borra «Distribución»
- **Entonces** responde 409 y siguen las dos.

### AC-204 — Nombre no válido
- **Dado** el árbol de partida
- **Cuando** se crea o se renombra una categoría con el nombre vacío, con uno de 61
  caracteres o con uno que solo tiene signos
- **Entonces** responde 422, nombra el campo y no repite lo escrito.

### AC-205 — Categoría inexistente
- **Dado** un identificador que no es de ninguna categoría
- **Cuando** se renombra o se borra
- **Entonces** responde 404.
- **Y** si es el lugar donde se crea o adonde se mueve otra, responde 422.

### AC-206 — Cambio sin decir cuál
- **Dado** una categoría
- **Cuando** se envía un cambio sin ningún campo, o con `name` a `null`
- **Entonces** responde 422 y la categoría sigue igual.

### AC-207 — La acción y su anotación van juntas
- **Dado** un fallo al escribir en `audit_log`
- **Cuando** se crea, se renombra, se mueve o se borra una categoría
- **Entonces** responde 500 y el árbol no cambia.

### AC-208 — Qué se anota
- **Dado** una categoría que se crea, se renombra, se mueve y se borra
- **Cuando** se consulta `audit_log`
- **Entonces** hay una anotación por acción, con quién, cuál y cuándo.
- **Y** ninguna lleva nombres ni taller.

### AC-209 — Borrar una categoría con documentos
- **Dado** una categoría con un documento, aunque esté en la papelera de otro taller
- **Cuando** el `admin` la borra sin indicar otra
- **Entonces** responde 409, sin decir cuántos hay ni de quién, y no cambia nada.
- **Y** si la sustituta no existe o es ella misma, responde 422.
- **Y** si falla `audit_log`, responde 500 y los documentos siguen en su categoría.

## Degradación

### AC-301 — Sin IA y sin internet
- **Dado** `LLM_ENABLED=false` y sin salida a internet
- **Cuando** se usa el módulo
- **Entonces** todo funciona con normalidad.

## Cómo se comprueba cada uno

| Criterios | Dónde |
|---|---|
| Reglas del árbol: nombres, niveles, movimientos y borrado | `backend/tests/unit/`, sin base de datos (`TEST-R003`) |
| AC-001 a AC-301 | `backend/tests/integration/`, con SQLite real |

`TEST-R010` no se aplica: este módulo no guarda datos privados de ningún taller.

## Trazabilidad

| Regla | Criterios |
|---|---|
| `TAX-R001` | AC-001, AC-003, AC-004, AC-202 |
| `TAX-R002` | AC-111, AC-209 |
| `TAX-R003` | AC-001, AC-002, AC-201 |
| `TAX-R004` | AC-101, AC-102, AC-105, AC-107 |
| `TAX-R005` | AC-103 |
| `TAX-R006` | AC-005, AC-104, AC-110, AC-202 |
| `TAX-R007` | AC-006, AC-202, AC-203 |
| `API-R001` | AC-108, AC-205, AC-206 |
| `API-R003` | AC-204 |
| `API-R004` | AC-109 |
| `ARCH-R008` | AC-301 |
| `DATA-R009` | AC-106, AC-207, AC-208, AC-209 |
| `WKS-R005` | AC-111, AC-209 |
