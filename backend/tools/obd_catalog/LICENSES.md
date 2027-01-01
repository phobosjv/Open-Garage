# Fuentes del catálogo de códigos de avería

El catálogo sale de tres fuentes (ADR-0030 y ADR-0032). Por qué estas, y qué se toma de cada una, en
[`data_governance.md`](../../../docs/governance/data_governance.md#origen-de-los-códigos-de-avería).

## OBDex

Los códigos genéricos: título, descripción, causas y síntomas.

- <https://github.com/foerbsnavi/obdex>, en el commit `143c98abd01df1710f9b55767ae9f1c4079f0a4b`.
- Datos en dominio público (CC0-1.0). No pide reconocimiento; se le da igual, con la línea que
  propone:

> OBD-II code data: [obdex](https://github.com/foerbsnavi/obdex) (CC0-1.0)

## dtc-database

Los códigos de marca: su título.

- <https://github.com/Wal33D/dtc-database>, en el commit `a39716faaa75d0089bf5e9acb505ed2898277997`.
- Con la licencia MIT, cuyo aviso hay que conservar:

```text
MIT License

Copyright (c) 2024 Wal33D (Waleed Judah)

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## OBDb

Los códigos de marca que dtc-database no trae: su título. Solo de las marcas con lista propia.

- <https://github.com/OBDb>, la lista `dtcs/v1/default.json` de cada marca, en estos commits:
  - Volkswagen: `9370100809b3919cc1203cd75e4f7d60cbf12013`
  - Hyundai: `3e763addf02bd03452d0379db188b66db475161e`
  - Peugeot: `fbd2caa3aa55164473b23070c86b4ba197befea5`
  - Nissan: `f34591a7247456123596ed0c16e302d723f6936b`
- Autoría: OBDb y quienes colaboran en él.
- Licencia: Creative Commons Attribution-ShareAlike 4.0 International (CC-BY-SA-4.0),
  <https://creativecommons.org/licenses/by-sa/4.0/>. Se usa tal cual, sin garantías.
- Cambios: de cada código solo se toman el código y el título, sin su grupo ni su ruta, y el título
  se traduce al español. Esos títulos y su traducción en `translations.jsonl` se publican con la
  misma licencia, CC-BY-SA-4.0. La ficha de cada código dice si sale de OBDb.

## La traducción

Los textos en español de `translations.jsonl` los tradujo una IA al preparar los datos, con el
glosario de `glossary.csv` y las comprobaciones de `checks.py`. Cada línea dice de qué tanda sale.
