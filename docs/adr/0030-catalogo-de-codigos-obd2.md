# ADR-0030 — Catálogo de códigos de avería: de dónde sale y cómo se traduce

- **Estado:** aceptado
- **Fecha:** 2027-01-01
- **Reglas relacionadas:** `OBD-R001` a `OBD-R008`, `DATA-R004`, `DATA-R005`, `PERS-R004`

## Contexto

E10 da a los talleres un catálogo de códigos de avería OBD2 con su significado, sin internet. El
propietario decidió que traiga los códigos genéricos y también los de marca, en español, con
título, descripción, causas y síntomas, y que solo el `admin` lo cambie.

Los hechos, consultados en enero de 2027:

- La norma que define los códigos genéricos, SAE J2012 (igual a ISO 15031-6), es de pago y tiene
  derechos de autor. No se puede copiar su texto.
- **OBDex** publica 9.533 códigos genéricos (P0, P2, P3, B0, C0, U0 y U3) con los datos en
  dominio público (CC0). Dice haber escrito cada texto a partir de normativa, boletines de
  fabricantes y documentos de servicio, sin copiar listas de otras webs ni usar IA, y haberlos
  revisado código a código entre octubre y noviembre de 2026. Trae título, descripción, causas
  con su probabilidad, síntomas, y coste y horas estimados de reparación, en inglés y alemán. No
  trae códigos de marca.
- Para los de marca no hay ninguna fuente con el origen claro. La más completa,
  **Wal33D/dtc-database**, tiene licencia MIT, pero no dice de dónde salen sus datos. Tras quitar
  duplicados trae unos 2.500 textos distintos con marca, de una línea cada uno, sobre todo de marcas
  americanas y japonesas. De las europeas solo trae Volkswagen, BMW, Jaguar y Mercedes. Otros
  2.620 códigos no dicen de qué marca son.
- Los textos distintos de OBDex suman 1,6 millones de palabras en inglés. El 75 % son las
  descripciones.

## Alternativas consideradas

### Códigos de marca

#### A — Solo los genéricos, y los de marca a mano
Ventajas: todo lo que se publica tiene un origen conocido y libre.
Inconvenientes: el catálogo empieza sin ningún código de marca.

#### B — Los de Wal33D/dtc-database que dicen su marca
Ventajas: unos 2.500 textos de marca desde el primer día.
Inconvenientes: se desconoce de dónde salen. Si los copió de otras webs, publicarlos en un
repositorio público puede infringir derechos de autor. Faltan las marcas más comunes en España.

#### C — Descargarlos de una web al usarla
Inconvenientes: no funciona sin internet, y el problema de los derechos es el mismo.

### Traducción

#### A — No traducir
Inconvenientes: el propietario lo quiere en español.

#### B — Traducirlo todo antes de usarlo
Inconvenientes: muchas sesiones de trabajo antes de que sirva para algo.

#### C — Todo menos las descripciones, que siguen después por tandas
Ventajas: el catálogo sirve desde el principio en español para lo que más se mira: qué es, por qué
pasa y qué se nota. Las descripciones se ven en inglés mientras tanto.

## Decisión

1. **Genéricos de OBDex y de marca de Wal33D/dtc-database, solo los que dicen su marca** (opción
   B de los de marca). El propietario conoce el riesgo de derechos de la segunda fuente y lo acepta.
   Los de las marcas que faltan los añade el `admin`.
2. **Traducción C.** Títulos, causas, síntomas y códigos de marca, en español desde el principio.
   Las descripciones, por tandas y empezando por los códigos más comunes.
3. **La traducción la hace la IA al preparar los datos**, no la aplicación al usarse. Va con un
   glosario técnico fijo y con comprobaciones automáticas: que no cambie ningún código, banco,
   sensor, cilindro, número ni unidad. El propietario revisa una muestra de unos 50 códigos comunes
   antes de dar por buena cada forma de traducir. **Es una excepción** a la política de uso de IA,
   según la cual nada generado por IA llega a `main` sin lectura humana: cientos de miles de
   palabras no se pueden leer enteras. Por eso la aplicación dice en cada ficha que el texto es
   una traducción automática (`OBD-R004`).
4. Se guarda el original en inglés de todo lo traducido, para comprobarlo y para volver a
   traducirlo. De OBDex no se toman el coste ni las horas de reparación, que dependen del taller y
   del país, ni el alemán.
5. El catálogo entra en la base de datos con una migración y un fichero de datos al lado, como los
   modelos de partida (`PERS-R004`). Cada tanda de traducción es otra migración. Solo cambia los
   códigos que el `admin` no ha tocado (`OBD-R005`).
6. El repositorio incluye el aviso de la licencia MIT de Wal33D/dtc-database y reconoce a OBDex,
   aunque CC0 no lo exige.

## Consecuencias

**Positivas**
- Funciona sin internet y sin IA: el catálogo ya está traducido al instalarlo.
- Los genéricos tienen un origen claro, revisado y libre.
- El `admin` puede completar y corregir lo que falte sin esperar a otra versión.

**Negativas y deuda aceptada**
- Los códigos de marca tienen un origen desconocido y cubren mal las marcas comunes en España.
- La traducción no la lee entera ninguna persona. Puede haber errores técnicos que las
  comprobaciones no detectan.
- Las descripciones se ven en inglés hasta que llegue su tanda.
- El repositorio crece varios megas con los datos.

Fuentes: <https://github.com/foerbsnavi/OBDex> · <https://github.com/Wal33D/dtc-database> ·
<https://saemobilus.sae.org/standards/j2012_201612-diagnostic-trouble-code-definitions>

**Cuándo reconsiderar**
- Si quien tenga los derechos de algún texto lo pide, o se encuentra de dónde salen los de marca:
  se quitan o se cambian por otros con origen claro.
- Si la aplicación se hace pública o se abre a más gente (como los documentos de terceros en
  `data_governance.md`).
- Si la revisión de la muestra o el uso encuentran errores de traducción frecuentes.
