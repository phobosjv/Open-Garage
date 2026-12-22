# ADR-0016 — Dos excepciones al aislamiento en la gestión de cuentas

- **Estado:** aceptado
- **Fecha:** 2026-12-22
- **Sustituye parcialmente a:** ADR-0012, solo en que el rol `admin` nunca da acceso a los
  datos de otro taller y en que nada revela lo que hay en otro taller
- **Reglas relacionadas:** `WKS-R004`, `WKS-R005`, `SEC-R003`, `IDN-R002`, `IDN-R003`,
  `IDN-R005`–`IDN-R007`

## Contexto

ADR-0012 aísla los talleres: ser `admin` no permite ver los datos privados de los demás, y
pedir algo de otro taller responde como si no existiera. Al concretar las cuentas (E2)
aparecen dos choques:

1. **Contraseñas olvidadas.** No hay correo para recuperarlas, así que alguien tiene que
   restablecerlas. Cada responsable lo hace en su taller, pero también él puede olvidar la
   suya. Quien se la restablezca conocerá la contraseña temporal y podría entrar en su cuenta.
2. **Nombres de usuario.** Para entrar sin indicar el taller, el nombre tiene que ser único en
   toda la instalación. Entonces, «ese nombre no está disponible» revela que alguien lo usa.

## Alternativas consideradas

### A — La contraseña de un responsable, solo con un comando en el servidor
Ventajas: `WKS-R005` se cumple sin excepciones.
Inconvenientes: cada olvido obliga a conectarse al mini-PC.

### B — La contraseña de un responsable, también desde la web y por el `admin`
Ventajas: se resuelve en el momento, desde cualquier sitio.
Inconvenientes: el `admin` podría entrar en el taller de otro.

### C — Nombre único dentro de cada taller, entrando con `usuario@taller`
Ventajas: no revela nada.
Inconvenientes: más largo de escribir, sobre todo en el móvil.

### D — Nombre único en toda la instalación
Ventajas: se entra con un nombre corto.
Inconvenientes: al crear una cuenta se sabe si el nombre está ocupado.

## Decisión

**Opciones B y D**, elegidas por el propietario. Entre un grupo pequeño de personas invitadas,
la comodidad diaria pesa más que esos dos riesgos. Se acotan así:

- **No puede pasar inadvertido.** Al restablecer una contraseña, la anterior deja de valer, se
  cierran las sesiones de esa cuenta y queda anotado en `audit_log` (`IDN-R006`, `IDN-R007`).
- **La temporal sirve una vez.** La genera el servidor, caduca y hay que cambiarla al entrar
  (`IDN-R005`): lo que conoce el `admin` deja de valer.
- **El `admin` no puede añadir responsables a un taller en marcha** (`IDN-R003`). Crea al
  primero junto con el taller y, desde ahí, los crean los propios responsables. Si pudiera
  añadirlos después, podría crearse una cuenta y entrar sin que nadie lo notara. Esto precisa
  `SEC-R003`, que no lo aclaraba.
- **El aviso de nombre ocupado no dice más** (`IDN-R002`): ni en qué taller está, ni si la
  cuenta sigue activa.

El resto de ADR-0012 sigue vigente. En particular, el `admin` no ve ni gestiona las cuentas
`user` de otros talleres.

## Consecuencias

**Positivas**
- Un olvido se resuelve sin tocar el servidor.
- Se entra con usuario y contraseña, sin nada más que recordar.

**Negativas y deuda aceptada**
- Frente al `admin`, el aislamiento pasa de «no puede entrar» a «no puede entrar sin que se
  note». Hay que decírselo a quienes usen la aplicación, igual que ya se les avisa de que
  puede leer la base de datos y las copias de seguridad.
- Quien crea cuentas puede averiguar qué nombres están en uso.

**Cuándo reconsiderar**
- Si se da de alta un taller que no deba depender de la confianza en el `admin`: entonces,
  opción A.
- Si la aplicación se abre a personas que no se conocen entre sí.
