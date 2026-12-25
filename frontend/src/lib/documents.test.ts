import { expect, test } from 'vitest'

import { aDocument, aPreparation } from '../test/fake-api'
import type { FileFormat } from './api-types'
import { downloadUrl, isPhoto, openUrl, sizeText, viewerPath } from './documents'

const FILE = '/api/v1/documents/documento-1/file'
const PDF = '/api/v1/documents/documento-1/pdf'

const aFile = (format: FileFormat, has_pdf = false) =>
  aDocument({
    file: { format, size_bytes: 1000, original_name: `algo.${format}` },
    preparation: aPreparation({ has_pdf }),
  })

test.each<[FileFormat, boolean, string | null]>([
  ['pdf', false, FILE],
  ['jpg', false, FILE],
  ['png', false, FILE],
  ['webp', false, FILE],
  ['txt', false, FILE],
  ['docx', true, PDF],
  ['xlsx', true, PDF],
  ['docx', false, null],
  ['xlsx', false, null],
])('AC-016: qué se abre de un %s, con versión en PDF: %s', (format, hasPdf, url) => {
  expect(openUrl(aFile(format, hasPdf))).toBe(url)
})

const VIEWER = '/documentos/documento-1/ver'

test.each<[FileFormat, boolean, string | null]>([
  ['pdf', false, VIEWER],
  ['jpg', false, VIEWER],
  ['png', false, VIEWER],
  ['webp', false, VIEWER],
  ['docx', true, VIEWER],
  ['xlsx', true, VIEWER],
  ['docx', false, null],
  // El navegador ya lo muestra bien.
  ['txt', false, null],
])('AC-016: si un %s se ve en el visor, con versión en PDF: %s', (format, hasPdf, path) => {
  expect(viewerPath(aFile(format, hasPdf))).toBe(path)
})

test('AC-022: solo las fotos se ven como fotos', () => {
  const formats: FileFormat[] = ['pdf', 'jpg', 'png', 'webp', 'txt', 'docx', 'xlsx']
  expect(formats.filter((format) => isPhoto(aFile(format)))).toEqual(['jpg', 'png', 'webp'])
})

test('se abre por la página encontrada', () => {
  expect(openUrl(aFile('pdf'), 42)).toBe(`${FILE}#page=42`)
  expect(openUrl(aFile('docx', true), 3)).toBe(`${PDF}#page=3`)
  expect(openUrl(aFile('docx'), 3)).toBeNull()
})

test('AC-016: siempre se descarga el original', () => {
  expect(downloadUrl('documento-1')).toBe(`${FILE}?download=true`)
})

test('un identificador que venga de la dirección no puede llevar a otra ruta', () => {
  expect(downloadUrl('../sessions?x=')).toBe(
    '/api/v1/documents/..%2Fsessions%3Fx%3D/file?download=true',
  )
})

test.each([
  [0, '0 KB'],
  [1, '1 KB'],
  [340 * 1024, '340 KB'],
  [1024 * 1024, '1 MB'],
  [17.5 * 1024 * 1024, '17,5 MB'],
  [200 * 1024 * 1024, '200 MB'],
])('%s bytes son «%s»', (bytes, text) => {
  expect(sizeText(bytes)).toBe(text)
})
