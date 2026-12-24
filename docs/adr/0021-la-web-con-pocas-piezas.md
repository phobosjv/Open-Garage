# ADR-0021 — La web, con pocas piezas y sin librería de componentes

- **Estado:** aceptado
- **Fecha:** 2026-12-24
- **Reglas relacionadas:** `WEB-R001` a `WEB-R009`, `API-R001`, `SEC-R012`, `CODE-R010`

## Contexto

ADR-0001 eligió React y Vite. Con las primeras pantallas hay que decidir de dónde salen el aspecto, los
datos y la letra, y cómo se prueba.

- La usan pocas personas, casi siempre con un móvil y con las manos ocupadas.
- Tiene que funcionar sin internet y sin pedir nada a otros sitios.
- La mantiene una sola persona, con ayuda de una IA. Cada librería añadida hay que actualizarla y
  vigilarla (`SEC-R012`).
- Son trece pantallas en esta entrega: listas, fichas y formularios. No hay gráficos ni datos que
  cambien mientras se miran, salvo la preparación de un documento.
- Node 20, con el que se construye la web, dejó de recibir correcciones de seguridad en abril de 2026.
  Las versiones actuales de jsdom y de axe para Playwright ya no funcionan con él.

## Alternativas consideradas

### El aspecto

**A — Una librería de componentes**, como MUI o Mantine. Trae hechos botones, ventanas y formularios
accesibles. Pero añade peso a la descarga, impone su aspecto y sus versiones grandes obligan a rehacer
pantallas.

**B — Tailwind.** El aspecto se escribe dentro de cada componente. Es rápido para quien lo conoce, y una
herramienta más que aprender y actualizar.

**C — CSS normal**, con variables para los colores y un fichero por componente (*CSS Modules*, que ya
trae Vite). No añade nada. A cambio, la accesibilidad de cada pieza es cosa nuestra.

### Los datos

**D — TanStack Query.** Guarda las respuestas, las comparte entre pantallas y las renueva. Pero casi todo
lo que ofrece es para reutilizar respuestas guardadas, y aquí hay que hacer lo contrario: olvidarlas al
salir (`WEB-R007`).

**E — Un cliente propio y pequeño**, que hace las peticiones, traduce los errores y cancela lo que ya no
hace falta. Cada pantalla pide lo suyo.

### Los tipos de la API

**F — Escribirlos a mano.** Se quedan atrás en cuanto cambia la API.

**G — Generarlos del esquema OpenAPI**, que ya está congelado y es la fuente de verdad (`API-R001`).

### La letra

**H — La del dispositivo.** No pesa nada, y cada móvil la muestra distinta.

**I — Una propia, incluida en la aplicación.** Barlow se inspira en las matrículas y en las señales de
tráfico de California, es estrecha y se lee bien en un móvil. Su licencia, OFL 1.1, permite incluirla.
Son cinco ficheros y unos 110 KB, que se descargan una vez.

## Decisión

**C, E, G e I.**

- Las piezas del navegador, antes que las propias: ventanas con `<dialog>`, listas con `<select>`,
  fechas y números con su propio campo. Ya son accesibles y todo el mundo sabe usarlas en su móvil.
- Una pieza pasa a `components/` cuando la usan tres pantallas (`CODE-R010`).
- La letra, solo con los caracteres latinos y los grosores que se usan. Si falta alguno, lo pone la
  letra del dispositivo.
- **Pruebas.** Vitest con Testing Library y jsdom para las piezas. Playwright para unos pocos recorridos
  completos contra la aplicación de verdad, con axe para la accesibilidad.
- **Node 24**, que recibe correcciones hasta abril de 2028.

Para usar la aplicación solo se añade la letra. Lo demás son herramientas de quien la desarrolla:
`openapi-typescript`, Testing Library, jsdom, Playwright y axe. No llegan al navegador ni al servidor.

## Consecuencias

**Positivas**
- La web pesa poco y se abre rápido con la cobertura de un taller.
- Poco que actualizar: React, su enrutador y la letra.
- Si alguien cambia la API, la web deja de compilar. No hace falta que nadie se acuerde de avisar.

**Negativas y deuda aceptada**
- La accesibilidad de las piezas propias hay que probarla. Por eso está en la CI.
- Al volver a una pantalla se piden otra vez los datos, salvo los resultados de la última búsqueda.
- Los recorridos con Playwright alargan la CI unos minutos.
- El equipo de desarrollo tiene Node 20. Habrá que instalar el 24, o usar uno aparte para este proyecto.

**Cuándo reconsiderar esta decisión**
- Si E12 necesita trabajar sin conexión y enviar los cambios después: es lo que mejor hace D.
- Si más de cinco pantallas tienen que compartir y refrescar los mismos datos.
- Si hacen falta piezas difíciles de hacer accesibles, como una tabla que se edita o un calendario.
