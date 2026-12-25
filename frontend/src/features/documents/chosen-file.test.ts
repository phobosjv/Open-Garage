import { expect, test } from 'vitest'

import { aFile } from '../../test/fake-api'
import { isIntact, problemOf, suggestionFor } from './chosen-file'

const MB = 1024 * 1024

test.each([
  ['frenos_ibiza_v2.pdf', 'Frenos ibiza v2'],
  ['Par de apriete - culata.PDF', 'Par de apriete culata'],
  ['  __Motor--1.9__TDI_.docx', 'Motor 1.9 TDI'],
  // Aquí la tilde es un signo aparte, como la escribe un Mac.
  ['me\u0301canica.txt', 'Mécanica'],
  ['ñandú.xlsx', 'Ñandú'],
  ['sin extension', 'Sin extension'],
  ['v2.0 final.pdf', 'V2.0 final'],
])('AC-015: de «%s» sale el título «%s»', (name, title) => {
  expect(suggestionFor(aFile(name, 'application/pdf'))).toEqual({ title, kind: '' })
})

test('el título propuesto cabe en su campo', () => {
  expect(suggestionFor(aFile(`${'a'.repeat(200)}.pdf`)).title).toHaveLength(150)
})

test.each([
  'IMG_2041.jpg',
  'IMG_20261224_101530.jpg',
  'IMG-20261224-WA0003.jpg',
  'DSC01234.JPG',
  'PXL_20261224_101530123.MP.jpg',
  '20261224_101530.jpg',
  'image.jpg',
  'Screenshot_20261224-101530.png',
  'Captura de pantalla 2026-12-24 a las 10.15.30.png',
  'WhatsApp Image 2026-12-24 at 10.15.30 AM.jpeg',
])('AC-105: de «%s» no sale ningún título', (name) => {
  expect(suggestionFor(aFile(name, 'image/jpeg'))).toEqual({ title: '', kind: 'photo' })
})

test('AC-105: de una foto con un nombre que dice algo, sí', () => {
  const photo = aFile('fusibles_ibiza.jpg', 'image/jpeg')
  expect(suggestionFor(photo)).toEqual({ title: 'Fusibles ibiza', kind: 'photo' })
})

test.each([
  ['manual.pdf', ''],
  ['MANUAL.PDF', 'application/pdf'],
  ['foto.jpeg', 'image/jpeg'],
  ['notas.txt', 'text/plain'],
  ['hoja.xlsx', ''],
  // Un móvil puede dar el tipo y no el nombre. Y si no da ninguno, decide el servidor.
  ['documento', 'application/pdf'],
  ['descarga.bin', 'application/pdf'],
  ['documento', ''],
])('«%s», de tipo «%s», se puede enviar', (name, type) => {
  expect(problemOf(aFile(name, type), 200)).toBeNull()
})

test.each([
  ['video.mp4', 'video/mp4'],
  ['foto.heic', 'image/heic'],
  ['macros.docm', ''],
  ['antiguo.doc', 'application/msword'],
])('AC-206: «%s» no se admite', (name, type) => {
  expect(problemOf(aFile(name, type), 200)).toMatch(/^Solo se admiten PDF, fotos/)
})

test('AC-206: el máximo es el vigente, y justo ese tamaño cabe', () => {
  const type = 'application/pdf'
  expect(problemOf(aFile('manual.pdf', type, 50 * MB), 50)).toBeNull()
  const text = 'El documento supera el máximo de 50 MB'
  expect(problemOf(aFile('manual.pdf', type, 50 * MB + 1), 50)).toBe(text)
})

test('AC-209: se sabe si un fichero ha cambiado o ya no está', async () => {
  const file = aFile('manual.pdf')
  expect(await isIntact(file)).toBe(true)
  // Firefox lee el nuevo, con el tamaño del anterior. Los demás no lo dejan leer.
  expect(await isIntact(aFile('manual.pdf', '', 9))).toBe(false)
  file.stream = () => new ReadableStream({ start: (reader) => reader.error(new Error('no está')) })
  expect(await isIntact(file)).toBe(false)
})
