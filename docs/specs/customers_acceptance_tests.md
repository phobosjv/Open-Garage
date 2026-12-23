# Criterios de aceptación — `customers`

> Fuente de verdad de los tests (`TEST-R002`). Se escriben antes del código y no se
> modifican para que pasen (`TEST-R001`).

Salvo que se diga otra cosa, quien actúa es un `user`. Nombres, teléfonos y matrículas son
inventados. Eliminar un coche se prueba en
[`vehicles_acceptance_tests.md`](vehicles_acceptance_tests.md).

## Camino feliz

### AC-001 — Dar de alta un cliente
- **Dado** una cuenta de cualquier rol
- **Cuando** da de alta un cliente solo con el nombre
- **Entonces** responde 201, con el teléfono y las notas vacíos.
- **Y** aparece en la lista de su taller.

### AC-002 — Ficha completa
- **Dado** un cliente nuevo
- **Cuando** se da de alta con el teléfono «+34 600-00.00 00» y unas notas de varias líneas
- **Entonces** al consultarlo se reciben el teléfono «+34600000000» y las notas con sus saltos
  de línea.

### AC-003 — Modificar un cliente
- **Dado** un cliente con teléfono y notas
- **Cuando** se cambian las notas y se envía el teléfono con `null`
- **Entonces** cambian las notas, se vacía el teléfono y el nombre sigue igual.

### AC-004 — Lista por nombre
- **Dado** los clientes «bruno», «Zoe», «Álvaro» y «Ana»
- **Cuando** se pide la lista
- **Entonces** salen «Álvaro», «Ana», «bruno» y «Zoe».

### AC-005 — Decir de quién es un coche
- **Dado** un cliente, y dos coches, uno de ellos nuevo
- **Cuando** se indica el cliente al dar de alta uno y al modificar el otro
- **Entonces** los dos coches muestran ese cliente.
- **Y** al pedir los coches del cliente salen esos dos y ninguno más.

### AC-006 — Cambiar o quitar el cliente de un coche
- **Dado** un coche con cliente
- **Cuando** se indica otro cliente, y después `null`
- **Entonces** pasa a ser del otro, y después de ninguno. Lo demás sigue igual.

### AC-007 — Borrar un cliente con coches
- **Dado** un cliente con un coche activo y otro archivado, los dos con todos sus datos
- **Cuando** el `owner` lo borra
- **Entonces** responde 204, y el cliente deja de existir.
- **Y** los dos coches siguen en el taller, sin cliente y con todo lo demás igual.
- **Y** los coches de otros clientes conservan el suyo.

### AC-008 — Borrar un cliente sin coches
- **Dado** un cliente sin coches
- **Cuando** lo borra el `owner`, o el `admin` en su propio taller
- **Entonces** responde 204, y al consultarlo, 404.

## Casos límite

### AC-101 — Clientes repetidos
- **Dado** un cliente con nombre y teléfono
- **Cuando** se da de alta otro con los mismos
- **Entonces** responde 201, y son dos clientes distintos.

### AC-102 — Lista por páginas
- **Dado** varios clientes con el mismo nombre
- **Cuando** se piden en páginas seguidas
- **Entonces** al juntarlas salen todos, sin repetir ninguno.

### AC-103 — Repetir un cambio ya hecho
- **Dado** un cliente
- **Cuando** se le envían los datos que ya tiene
- **Entonces** responde 200 y sigue igual.

### AC-104 — Coche archivado
- **Dado** un coche con cliente
- **Cuando** se archiva y se recupera
- **Entonces** conserva su cliente en todo momento.
- **Y** mientras está archivado también se le puede cambiar.

### AC-105 — Borrar dos veces
- **Dado** un cliente ya borrado
- **Cuando** se vuelve a borrar
- **Entonces** responde 404.

### AC-106 — Borrar al cliente mientras se le asocia un coche
- **Dado** dos peticiones simultáneas: una borra al cliente y la otra le asocia un coche
- **Cuando** se atienden
- **Entonces** el cliente queda borrado y el coche, sin cliente, sea cual sea el orden. La
  segunda petición responde 422 si llega después del borrado.

### AC-107 — Coches anteriores a los clientes
- **Dado** una instalación con coches, anterior a este módulo
- **Cuando** se actualiza
- **Entonces** los coches conservan todos sus datos y no tienen cliente.

## Casos de error

### AC-201 — Rol insuficiente
- **Dado** una cuenta `user`
- **Cuando** intenta borrar un cliente, incluso uno que ha creado
- **Entonces** responde 403 `permission_denied` y no cambia nada.

### AC-202 — Aislamiento entre talleres
- **Dado** dos talleres con clientes y coches
- **Cuando** uno lista, consulta, modifica o borra
- **Entonces** solo alcanza a los suyos. Un cliente del otro responde 404, igual que uno que no
  existe, y ni él ni sus coches cambian.
- **Y** tampoco los alcanza el `admin` desde el suyo.

### AC-203 — El taller no se elige
- **Dado** una sesión
- **Cuando** envía `workshop_id` al dar de alta o modificar un cliente
- **Entonces** responde 422 y no cambia nada.

### AC-204 — Cliente de otro taller en un coche
- **Dado** un cliente de otro taller
- **Cuando** se indica al dar de alta o modificar un coche
- **Entonces** responde 422, exactamente igual que con uno que no existe, y no cambia nada.
- **Y** si se piden sus coches, la colección va vacía.
- **Y** la base de datos rechaza la unión aunque se intente sin pasar por la aplicación.

### AC-205 — Cliente no válido
- **Dado** un cliente nuevo o uno que se modifica
- **Cuando** el nombre está vacío, es demasiado largo o solo tiene signos; el teléfono tiene
  letras, 5 cifras, 16 cifras o un `+` en medio; o las notas son demasiado largas
- **Entonces** responde 422, nombra el campo, no repite lo escrito y no cambia nada.

### AC-206 — Cliente inexistente
- **Dado** un identificador que no es de ningún cliente
- **Cuando** se consulta, se modifica o se borra
- **Entonces** responde 404.

### AC-207 — Cambio sin decir cuál
- **Dado** un cliente
- **Cuando** se envía un cambio sin ningún campo, o con el nombre a `null`
- **Entonces** responde 422 y no cambia nada.

### AC-208 — El borrado y su anotación van juntos
- **Dado** un cliente con coches y un fallo al escribir en `audit_log`
- **Cuando** se borra
- **Entonces** responde 500, el cliente sigue existiendo y sus coches siguen siendo suyos.

### AC-209 — Qué se anota
- **Dado** un cliente que se crea, se modifica y se borra
- **Cuando** se consulta `audit_log`
- **Entonces** hay una sola anotación, la del borrado, con quién, cuál, cuándo y en qué taller.

### AC-210 — Nada privado en los registros
- **Dado** un cliente con nombre, teléfono y notas
- **Cuando** se da de alta, se modifica, se rechaza un dato, se borra y falla la base de datos
- **Entonces** ninguno de esos datos aparece en los registros ni en `audit_log`.

### AC-211 — Lo borrado no queda en el fichero
- **Dado** un cliente con nombre, teléfono y notas, ya escrito en el fichero de la base de datos
- **Cuando** se borra y SQLite recicla su fichero auxiliar
- **Entonces** ninguno de esos textos aparece al leer los ficheros de la base de datos.

## Degradación

### AC-301 — Sin IA y sin internet
- **Dado** `LLM_ENABLED=false` y sin salida a internet
- **Cuando** se usa el módulo
- **Entonces** todo funciona con normalidad.

## Cómo se comprueba cada uno

| Criterios | Dónde |
|---|---|
| Validaciones y formato del teléfono | `backend/tests/unit/`, sin base de datos (`TEST-R003`) |
| AC-001 a AC-301 | `backend/tests/integration/`, con SQLite real |
| AC-202, AC-203 y AC-204 | Además, prueba de aislamiento del repositorio con dos talleres (`TEST-R010`) |

## Trazabilidad

| Regla | Criterios |
|---|---|
| `CUS-R001` | AC-001, AC-002, AC-205 |
| `CUS-R002` | AC-005, AC-006, AC-104 |
| `CUS-R003` | AC-204 |
| `CUS-R004` | Ninguna ruta crea un acceso para un cliente |
| `CUS-R005` | AC-001, AC-003, AC-008, AC-201 |
| `CUS-R006` | AC-007, AC-106, AC-208 |
| `WKS-R001` a `WKS-R005` | AC-202, AC-203, AC-204 |
| `API-R001` | AC-003, AC-206, AC-207 |
| `API-R003` | AC-205 |
| `API-R004` | AC-004, AC-102 |
| `ARCH-R008` | AC-301 |
| `DATA-R002` | AC-205, AC-210 |
| `DATA-R009` | AC-208, AC-209 |
| `DATA-R014` | AC-007, AC-008, AC-211 |
| `PERS-R004` | AC-107 |
