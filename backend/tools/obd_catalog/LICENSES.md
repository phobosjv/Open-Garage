# Fuentes del catálogo de códigos de avería

El catálogo sale de dos fuentes (ADR-0030). Por qué estas, y qué se toma de cada una, en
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

## La traducción

Los textos en español de `translations.jsonl` los tradujo una IA al preparar los datos, con el
glosario de `glossary.csv` y las comprobaciones de `checks.py`. Cada línea dice de qué tanda sale.
