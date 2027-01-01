# ADR-0032 — Códigos de marca de OBDb, y los de Peugeot para Citroën

- **Estado:** aceptado
- **Fecha:** 2027-01-01
- **Complementa a:** ADR-0030, y amplía la lista de marcas de ADR-0031
- **Reglas relacionadas:** `OBD-R002`, `OBD-R004`, `OBD-R005`, `OBD-R009`

## Contexto

Al ver que faltaban marcas comunes, el propietario pidió buscar otra fuente de códigos de marca.
Los hechos, consultados en enero de 2027:

- **OBDb** es un proyecto abierto de voluntarios que documenta cómo hablar con cada coche. Publica
  sus datos con licencia CC-BY-SA-4.0: se pueden usar citándolo, y lo que se haga a partir de ellos
  se publica con la misma licencia. Dice escribir cada código «con nuestras propias palabras» y
  comprobarlo en coches reales.
- De sus 77 marcas, cinco tienen lista de códigos: Volkswagen (104), Hyundai (129), Peugeot (13),
  Nissan (14) y una de genéricos (473). Audi y Citroën no tienen lista propia: apuntan a la de
  Volkswagen y a la de Peugeot. Renault, Dacia, Seat, Skoda, Cupra, Fiat, Kia y Volvo no tienen lista.
- Cada código trae solo su título. No trae descripción, causas ni síntomas.
- Frente a la lista de códigos de marca de ADR-0030, aporta 169 códigos nuevos: 129 de Hyundai, 13
  de Volkswagen, 13 de Peugeot y 14 de Nissan. Los otros 91 de Volkswagen ya están, y a veces las dos
  fuentes no dicen lo mismo: en P1102, una habla de tensión demasiado alta y la otra, de demasiado
  baja.

## Alternativas consideradas

### A — No añadir OBDb
Ventajas: dos fuentes y nada más que explicar.
Inconvenientes: Hyundai, una marca común, se queda sin ningún código.

### B — Añadir de OBDb solo los códigos que faltan
Ventajas: 169 códigos con el origen claro, sin tocar lo que ya está.
Inconvenientes: una tercera fuente, con otra licencia que hay que cumplir.

### C — Añadir OBDb y preferir su texto cuando las dos fuentes traen el mismo código
Ventajas: 91 títulos de Volkswagen pasarían a tener un origen conocido.
Inconvenientes: cambia textos que ya están traducidos y cuya revisión se acaba de aprobar, sin saber
cuál de las dos fuentes acierta cuando no coinciden.

## Decisión

1. **Opción B.** De OBDb entran los códigos de marca que la lista de ADR-0030 no trae con el mismo
   código y la misma marca, solo con su título. No entra su lista de genéricos: ya están los de OBDex.
2. Cada marca se fija a un commit, como las otras fuentes:
   - Volkswagen `9370100809b3919cc1203cd75e4f7d60cbf12013`
   - Hyundai `3e763addf02bd03452d0379db188b66db475161e`
   - Peugeot `fbd2caa3aa55164473b23070c86b4ba197befea5`
   - Nissan `f34591a7247456123596ed0c16e302d723f6936b`
3. Son un cuarto origen, `obdb`, que la ficha muestra (`OBD-R004`). Se traducen como los demás.
4. El repositorio cita a OBDb con su licencia. Sus textos y su traducción al español se publican con
   CC-BY-SA-4.0. Afecta solo a esos datos, no al código de la aplicación.
5. **Los códigos de Peugeot valen también para Citroën**, como hace OBDb, y lo dicen (`OBD-R009`). Es
   la ampliación de la lista de marcas fija de ADR-0031. DS no entra: OBDb no la une a Peugeot.

## Consecuencias

**Positivas**
- Hyundai tiene 129 códigos, y Peugeot y Citroën, 13.
- Los nuevos tienen un origen conocido y una licencia clara.

**Negativas y deuda aceptada**
- Una tercera licencia: hay que mantener la cita y publicar su traducción con la misma licencia.
- Lo que OBDb publique más adelante no entra solo: las versiones nuevas del catálogo no añaden
  códigos (`OBD-R005`).
- Siguen sin códigos Renault, Dacia, DS, Fiat, Opel y Volvo, además de los 13 de Peugeot, que son
  pocos.

Fuentes: <https://github.com/OBDb> · <https://github.com/OBDb/Citroen/blob/main/dtcs/v1/default.json> ·
<https://creativecommons.org/licenses/by-sa/4.0/>

**Cuándo reconsiderar**
- Si OBDb publica listas de más marcas, sobre todo de las que faltan: otra decisión para añadirlas.
- Si el uso muestra cuál de las dos fuentes acierta en los códigos de Volkswagen que no coinciden:
  entonces la opción C, o corregirlos uno a uno.
