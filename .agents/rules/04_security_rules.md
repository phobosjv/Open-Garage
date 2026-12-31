# 04 — Seguridad

| ID | Regla |
|---|---|
| `SEC-R001` | Contraseñas con Argon2id. Nunca se registran, ni truncadas, ni en depuración. |
| `SEC-R002` | Sesión en cookie `HttpOnly`, `SameSite=Lax`, y `Secure` cuando se sirva por HTTPS. |
| `SEC-R003` | El `admin` crea los talleres y a sus responsables (`owner`); cada responsable crea las cuentas de su taller. Sin auto-registro abierto. |
| `SEC-R004` | Rate limiting en el login. Retardo creciente tras varios fallos. |
| `SEC-R005` | Toda ruta salvo login, salud, y el nombre y el logo de la aplicación (ADR-0026) exige sesión válida. Las de administración exigen rol `admin`, verificado en el servidor, nunca solo en la interfaz. |
| `SEC-R006` | Sin secretos en el repositorio. Solo `.env.example` con nombres y valores neutros. |
| `SEC-R007` | Desde fuera se entra solo por la red privada de Tailscale (ADR-0015). Nunca con `tailscale funnel` ni con otro túnel público. `SESSION_COOKIE_SECURE=true`. |
| `SEC-R008` | Toda ruta de fichero se resuelve y se valida contra `STORAGE_ROOT`. Ningún parámetro de usuario construye una ruta directamente. |
| `SEC-R009` | Las subidas validan el tipo MIME **real** (no la extensión) y el tamaño máximo antes de escribir en disco. Los nombres de fichero se normalizan; el nombre original se guarda como metadato. |
| `SEC-R010` | Los PDFs y las imágenes se sirven con `Content-Disposition` y CSP restrictiva. Nunca se ejecuta contenido subido. |
| `SEC-R011` | Los mensajes de error al usuario no filtran rutas del sistema, trazas ni detalles internos. |
| `SEC-R012` | Las dependencias se revisan periódicamente. Una vulnerabilidad crítica se trata como bug bloqueante. |
| `SEC-R013` | *Derogada por ADR-0011.* Prohibía cualquier envío a servicios externos. La sustituyen `SEC-R014`, `SEC-R015`, `DATA-R011` y `DATA-R012`. |
| `SEC-R014` | La IA externa está desactivada por defecto. Solo la activa el administrador, la interfaz avisa cuando se usa y **nunca** se pasa de local a externa de forma automática (ADR-0011). |
| `SEC-R015` | Las claves de API viven solo en `.env`. Nunca en la base de datos, los logs, las copias de seguridad, las respuestas de la API ni el navegador. El panel muestra si hay clave, no su valor. Excepción: los datos de acceso del destino de las copias, que el `admin` escribe en la web, viven en un fichero propio del servidor, con esas mismas garantías (ADR-0024, ADR-0025). |
| `WEB-R003` | La web no pide nada a otros sitios: tampoco letras, iconos ni estadísticas. Lo impiden la CSP y una prueba. |
| `WEB-R004` | Lo que escribe una persona o contiene un documento se muestra siempre como texto, nunca como código de la página. |

## Modelo de amenazas asumido

Red local doméstica, un administrador y un grupo reducido de aficionados, cada uno con su
taller aislado (ADR-0012). El aislamiento protege a unos usuarios de otros, no de quien
administra el servidor.
**No** se asume un atacante con acceso físico al servidor ni cifrado en reposo del
disco. Si el equipo va a estar en un local accesible, cifra el disco a nivel de
sistema operativo; eso está fuera del alcance de la aplicación.

Desde fuera se entra por una red privada (ADR-0015): un desconocido no llega ni a la
pantalla de acceso. Exponer la aplicación a internet cambia el modelo de amenazas por
completo y exige otro ADR.
