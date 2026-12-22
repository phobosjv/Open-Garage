# ADR-0009 — Autenticación por sesión en cookie, con Argon2id

- **Estado:** aceptado; sustituido parcialmente por ADR-0012 (roles y visibilidad por taller)
- **Fecha:** 2026-09-05
- **Reglas relacionadas:** `SEC-R001`–`SEC-R005`

## Contexto

Se requiere usuario y contraseña, con dos roles: `user` (consulta, sube documentos)
y `admin` (además configura la aplicación, gestiona cuentas, taxonomía y copias de
seguridad). Sin auto-registro: las cuentas las crea el administrador. Todos los
usuarios ven toda la documentación.

## Alternativas consideradas

### A — JWT en `localStorage`
Ventajas: patrón muy extendido, sin estado en el servidor.
Inconvenientes: accesible desde JavaScript, así que un XSS entrega el token;
revocar un token exige una lista de revocación, con lo que el supuesto beneficio
de no tener estado desaparece. Para una aplicación con un servidor y un usuario,
no aporta nada.

### B — Sesión en cookie `HttpOnly`
Ventajas: inaccesible desde JavaScript; revocación inmediata borrando la sesión;
más simple de implementar correctamente.
Inconvenientes: estado en el servidor (trivial en SQLite); requiere atención al
CSRF.

### C — Proveedor de identidad externo (OAuth, Keycloak)
Descartada: desproporcionado para dos o tres cuentas, y añade una dependencia
externa que rompe el funcionamiento sin internet.

## Decisión

**Opción B.** Sesión en cookie `HttpOnly`, `SameSite=Lax`, y `Secure` cuando se
sirva por HTTPS. Contraseñas con **Argon2id**. Sesiones en tabla de SQLite, con
caducidad y renovación por uso.

`SameSite=Lax` cubre el CSRF para el modelo de uso previsto; las operaciones de
administración destructivas exigen además confirmación explícita.

Roles verificados **en el servidor** en cada petición (`SEC-R005`). Ocultar un
botón en la interfaz no es control de acceso.

## Consecuencias

**Positivas**
- Un XSS no puede robar la sesión.
- Cerrar la sesión de un dispositivo es borrar una fila.
- Sin dependencias externas ni conexión a internet.

**Negativas y deuda aceptada**
- Estado de sesión en la base de datos. Irrelevante a esta escala.
- Sin segundo factor. Aceptable con acceso restringido a la red local (ADR-0008);
  si se expone la aplicación de forma permanente, habría que revisarlo.
