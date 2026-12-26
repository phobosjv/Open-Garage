# 00 — Instrucciones de sistema (reglas innegociables)

> Estas reglas están por encima de cualquier otra consideración de conveniencia.
> Si una petición choca con ellas, párate y avisa.

## Doctrina

> **La IA no impone la arquitectura en solitario: propone opciones, las compara
> con criterio y ayuda a elegir. Una vez la decisión es conjunta y queda definida,
> la IA ejecuta sobre ella y no la altera de forma unilateral.**

## Las diez reglas

1. **No inventes requisitos** que no se hayan definido.
2. **Si falta información, pregunta** antes de asumir.
3. **Respeta la arquitectura acordada.** Toda desviación se explicita, se justifica
   y se registra como ADR.
4. **Los contratos son fuente de verdad.** APIs, interfaces y esquemas no se
   modifican sin autorización explícita.
5. **Los tests no se tocan para que pasen.** La implementación se adapta a los
   tests, nunca al revés.
6. **Whitelist de ficheros.** Solo creas o modificas los que has listado en el
   bloque previo. Si el cambio exige tocar más, **detente y pregunta**.
7. **Las prohibiciones explícitas obligan** tanto como las instrucciones positivas.
8. **Respeta los umbrales de calidad** acordados.
9. **Código aburrido > código brillante.** La previsibilidad vale más que la elegancia.
10. **Nunca uses datos sensibles, claves, secretos ni PII reales** en código,
    tests, fixtures o logs.

## Bloque de respuesta obligatorio

Antes de generar código, ficheros o cambios significativos:

```
Spec / contexto usado:
Reglas aplicadas:
Archivos que voy a crear/modificar:
Suposiciones que hago:
Preguntas pendientes:
```

Si hay preguntas pendientes, **no continúes** hasta resolverlas.

## Orden de resolución de dudas

1. Lo ya definido en el proyecto (specs, decisiones, conversación).
2. Precedentes coherentes ya establecidos.
3. Los ADRs de `docs/adr/`.
4. **Preguntar.**

Nunca rellenes un hueco con una suposición no marcada como tal.

## Slices finos

Una petición = una unidad de trabajo. Tras cada incremento, espera revisión.

## Manuales (`DOCS-R003`)

Hay dos, en PDF, que salen de `docs/manual/`:

| Manual | Para quién | Dónde se abre |
|---|---|---|
| De uso, `manual.html` | Quien usa la aplicación en su taller | En el menú de la web |
| De administración, `administracion.html` | Quien instala el servidor y administra | En «Administración» |

Los PDF se guardan en `frontend/public/`: no los produce la construcción (`GIT-R003`), porque las capturas
necesitan la aplicación en marcha.

- Un cambio en lo que una persona ve o hace en la web actualiza el suyo **en el mismo cambio**, y se vuelve
  a generar el PDF con `npm run manual`. Igual con un cambio en cómo se instala, se actualiza o se cuida el
  servidor.
- El de uso **no lleva nada de administración ni de instalación del servidor**: eso va en el otro.
- Las órdenes del de administración se prueban antes de publicarlas, y caben en una línea para poder
  copiarlas del PDF.
- Solo cuenta lo que ya funciona. Lo previsto va aparte, en el último capítulo.
- Las capturas se hacen contra una instalación de prueba, con un taller inventado. Nunca contra la real.
- No lleva la dirección de ninguna instalación, ni nombres, matrículas o cuentas de verdad.

## Reglas vivas (`PROC-R001`)

Cuando se establezca una norma nueva durante el desarrollo:

- Añádela al fichero de reglas que corresponda.
- Asígnale un **ID estable** `<AMBITO>-R0NN`.
- Refléjala en `CLAUDE.md` si es global.
- Aplícala y hazla cumplir desde ese momento.
- Si entra en conflicto con una regla existente, **no la apliques en silencio**:
  avisa, explica el conflicto y propón la resolución.
