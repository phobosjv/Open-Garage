# Spec — `cimientos`

- **Contexto:** transversal (`shared/`, `platform/`, `worker/`, despliegue)
- **Épica:** `E1`
- **Estado:** aprobada e implementada; AC-402 comprobado desde fuera de casa el 2027-01-01; falta
  comprobar que en casa se entra sin internet
- **ADRs relacionados:** 0001, 0002, 0003, 0004, 0015, 0017, 0029

## Propósito

Que la aplicación arranque, conserve los datos, informe de sus fallos y se compruebe sola
en cada cambio. Al terminar no hay nada nuevo que usar, pero todo lo demás se apoya aquí.

## Punto de partida

Situación antes de E1:

| Pieza | Estado |
|---|---|
| Configuración por entorno, conexión SQLite, almacén de ficheros | Hecho y probado |
| Volúmenes de Docker y migraciones desde cero | Corregido; falta probar las imágenes |
| Errores uniformes, comprobación de estado, registros sin datos sensibles | Falta |
| Migraciones automáticas al arrancar | Falta |

## Alcance

- Arranque que se detiene con un mensaje claro si la configuración no es válida.
- Migraciones automáticas al arrancar, con copia previa de la base de datos.
- Formato único de error en toda la API.
- Comprobación de estado de la aplicación.
- Registros en JSON con identificador de petición y sin datos sensibles.
- Worker que arranca y se detiene limpiamente, todavía sin trabajos.
- Imágenes de Docker que se construyen y arrancan.
- Repositorio privado en GitHub con las comprobaciones automáticas en verde.

## Fuera de alcance

- Talleres, cuentas y sesión (E2).
- Cola de trabajos (E6), copias de seguridad completas y página de estado (E11).
- Instalación en el móvil (E12).
- Cualquier tabla de negocio: cada módulo crea las suyas.

## Reglas

| ID | Regla |
|---|---|
| `FND-R001` | Con una configuración inválida, la aplicación no arranca. El mensaje nombra la variable y nunca muestra su valor. |
| `FND-R002` | Las migraciones se aplican una sola vez por arranque, antes que la API y el worker, y con copia previa de la base de datos si hay cambios pendientes. |
| `FND-R003` | Si una migración falla, ni la API ni el worker arrancan, y la copia previa se conserva. La base de datos se queda como estaba antes de actualizar. |
| `FND-R004` | Todo error sale con el formato de `API-R003`. Un error inesperado devuelve un identificador de petición, nunca el detalle interno. |
| `FND-R005` | Los registros no incluyen los parámetros de la dirección, el cuerpo, las cookies ni las cabeceras de autenticación: una búsqueda puede contener una matrícula o un nombre. |
| `FND-R006` | Solo se publica la web, y solo en el propio equipo. Quien administra la instalación puede abrirla también a su red local, siempre cifrada (ADR-0022). La API, el worker y Ollama no son accesibles desde la red. |
| `FND-R007` | Las comprobaciones de estado no exigen sesión y no revelan rutas, versiones de dependencias ni errores internos. |

## Hallazgos en el código actual que E1 corrige

- Una `SECRET_KEY` inválida aparece escrita en el mensaje de error (`FND-R001`).
- Los registros de acceso de la API y de nginx guardan la dirección completa, con lo
  buscado (`FND-R005`).
- La API (8000) y Ollama (11434) quedan abiertos a toda la red local (`FND-R006`).
- La documentación interactiva de la API se publica sin sesión (`SEC-R005`). Pasa a existir
  solo en desarrollo.
- Los errores de SQL incluyen los datos de la consulta (`DATA-R002`).

## Valores acordados

| Parámetro | Valor | Motivo |
|---|---|---|
| Copias previas a migración que se conservan | 5 | Pesan poco: no incluyen los documentos |
| Registros por contenedor | 5 ficheros de 10 MB | Semanas de historial sin llenar el disco |
| Construcción de imágenes en CI | En cada pull request | Hoy solo al llegar a `main`, cuando ya es tarde |

## Dependencias

Ninguna. E2 depende de este módulo.

## Preguntas abiertas

- Ninguna.
