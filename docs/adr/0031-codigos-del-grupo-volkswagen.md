# ADR-0031 — Las marcas del grupo Volkswagen usan sus códigos de avería

- **Estado:** aceptado
- **Fecha:** 2027-01-01
- **Complementa a:** ADR-0030, sin sustituirlo
- **Reglas relacionadas:** `OBD-R002`, `OBD-R009`, `VEH-R006`

## Contexto

El catálogo de partida de ADR-0030 trae 528 códigos de marca de Volkswagen, y ninguno de Audi,
Cupra, Seat ni Skoda, que están entre las marcas más comunes en el taller.

Los hechos, consultados en enero de 2027:

- Los códigos propios de Volkswagen son del grupo entero. Los manuales de taller de sus marcas usan
  la misma tabla de códigos P1 (por ejemplo, el del Seat León), y OBDb, un proyecto abierto de
  voluntarios, no tiene lista propia para Audi: apunta a la de Volkswagen.
- El propietario pidió buscar otra fuente. No hay ninguna libre con códigos propios de Audi, Cupra,
  Seat ni Skoda. OBDb aporta otros códigos, de otras marcas; eso se decide aparte.
- La búsqueda no filtra por marca. Quien tiene un Seat delante ve «P1102 · Volkswagen» y no sabe
  que le sirve.

## Alternativas consideradas

### A — Copiar los de Volkswagen a cada marca del grupo
Ventajas: cada marca tiene sus códigos, como las demás.
Inconvenientes: 528 códigos repetidos cuatro veces. Una corrección del `admin` habría que hacerla
cinco veces, y las notas de los talleres quedan repartidas entre las copias.

### B — Que los de Volkswagen digan que valen también para Audi, Cupra, Seat y Skoda
Ventajas: un solo código, que se corrige una vez, con todas sus notas juntas.
Inconvenientes: hay que leer la marca con cuidado: el código dice «Volkswagen», aunque también sirve
para las demás.

### C — Grupos de marcas que el `admin` arma en la web
Ventajas: sirve para otros grupos sin otra decisión.
Inconvenientes: una tabla y una pantalla más para un solo caso. Un grupo mal armado enseña códigos
de una marca en coches de otra.

## Decisión

1. **Opción B.** Los códigos de Volkswagen valen también para Audi, Cupra, Seat y Skoda, y lo dicen
   en la lista y en la ficha (`OBD-R009`). La lista de marcas es fija; cambiarla exige otro ADR.
2. Las marcas se comparan como en `VEH-R006`: «Škoda» y «SKODA» valen igual que «Skoda». Vale para
   cualquier código de Volkswagen, también los que añada el `admin`.
3. Una de esas marcas puede tener además sus propios códigos. Son otros códigos (`OBD-R002`): salen
   junto al de Volkswagen, y cada uno con sus notas.
4. Las notas sobre un código de Volkswagen son de ese código, las escriba un taller que trabaja con
   Seat o con Audi.
5. No entran otras marcas del grupo, como Porsche, Bentley o Lamborghini, ni Hyundai con Kia: no
   hay nada que confirme que comparten los códigos.

## Consecuencias

**Positivas**
- Audi, Cupra, Seat y Skoda tienen 528 códigos desde el primer día.
- Un error en un código del grupo se corrige una vez.

**Negativas y deuda aceptada**
- Algún código puede no existir, o significar otra cosa, en un modelo concreto de otra marca del
  grupo, sobre todo en coches antiguos o con motores de otro fabricante. La ficha dice que es de
  Volkswagen, y el taller lo contrasta con su equipo de diagnosis.
- Los códigos de Volkswagen siguen teniendo el origen desconocido de ADR-0030.

Fuentes: <https://github.com/OBDb/Audi/blob/main/dtcs/v1/default.json> ·
<https://workshop-manuals.com/seat/leon-mk1/engine_mixture_preparation/motronic_injection_and_ignition_system_(1.8_l_engine)/self_diagnosis_v.a.g_inspection_service/fault_table_sae_p1_codes/>

**Cuándo reconsiderar**
- Si aparece una fuente libre con códigos propios de alguna de esas marcas.
- Si el uso muestra que los códigos del grupo no coinciden en sus marcas.
- Si hacen falta grupos de otras marcas: entonces la opción C.
- Si llega la ficha de un coche con los códigos de su marca, hoy fuera de alcance: un Seat mostrará
  también los de Volkswagen.
