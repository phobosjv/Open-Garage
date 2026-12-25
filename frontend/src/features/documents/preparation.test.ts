import { expect, test } from 'vitest'

import type { PreparationResponse } from '../../lib/api-types'
import { aDocument, aPreparation } from '../../test/fake-api'
import { preparationNotice } from './preparation'

const noticeOf = (changes: Partial<PreparationResponse>, isOwn = true) =>
  preparationNotice(aDocument({ is_own: isOwn, preparation: aPreparation(changes) }))

const PENDING = { state: 'pending', has_text: false } as const
const failed = (reason: string) => ({ state: 'failed', has_text: false, reason }) as const

test('AC-108: listo y con texto, no hay nada que decir', () => {
  expect(noticeOf({})).toBeNull()
})

test.each<[string, Partial<PreparationResponse>, RegExp, boolean]>([
  ['pendiente', PENDING, /^Preparándolo\. Ya puedes abrirlo; la búsqueda por dentro/, false],
  ['sin texto', { has_text: false }, /^No tiene texto que se pueda buscar$/, false],
  ['le falta texto', { is_partial: true }, /^Hay páginas que no se han podido leer/, true],
  // Ninguna página se ha podido leer: también le falta texto.
  ['le falta todo', { is_partial: true, has_text: false }, /^Hay páginas que no se han/, true],
  ['dañado', failed('damaged'), /^El fichero está dañado/, false],
  ['con contraseña', failed('protected'), /^El PDF tiene contraseña/, false],
  ['demasiado grande', failed('too_complex'), /^Es demasiado grande para prepararlo/, true],
  ['sin espacio', failed('storage_full'), /^No queda espacio para prepararlo$/, true],
  ['fallo inesperado', failed('unexpected_error'), /^No se ha podido preparar\. Vuelve a/, true],
  ['motivo desconocido', failed('algo_nuevo'), /^No se ha podido preparar\. Vuelve a/, true],
])('AC-108: %s', (_, preparation, text, canRetry) => {
  const notice = noticeOf(preparation)
  expect(notice?.text).toMatch(text)
  expect(notice?.canRetry).toBe(canRetry)
  // De otro taller, el mismo aviso y sin botón.
  expect(noticeOf(preparation, false)?.canRetry).toBe(false)
})

test('si no se puede volver a intentar, el aviso no lo pide', () => {
  expect(noticeOf(failed('unexpected_error'), false)?.text).toBe('No se ha podido preparar')
})

test('un Word a medio preparar solo se puede descargar, y se dice', () => {
  const word = aDocument({
    file: { format: 'docx', size_bytes: 1000, original_name: 'notas.docx' },
    preparation: aPreparation(PENDING),
  })
  expect(preparationNotice(word)?.text).toMatch(/^Preparándolo\. Ya puedes descargarlo/)
})
