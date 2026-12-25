import { expect, test } from 'vitest'

import { anAnnotation } from '../test/fake-api'
import { canDelete, withAnnotation, withoutAnnotation } from './annotations'

const at = (id: string, page: number | null, day = 1) =>
  anAnnotation({ id, page, created_at: `2026-12-0${day}T10:00:00Z` })
const LIST = [at('a', null), at('b', 3, 1), at('c', 3, 5), at('d', 40)]
const idsOf = ({ items }: { items: { id: string }[] }) => items.map(({ id }) => id).join('')

test('una nueva sale donde la pondría la API: por página y, en cada una, por fecha', () => {
  const page = { items: LIST, total: 4 }
  expect(idsOf(withAnnotation(page, at('x', null, 9)))).toBe('axbcd')
  expect(idsOf(withAnnotation(page, at('x', 3, 3)))).toBe('abxcd')
  expect(idsOf(withAnnotation(page, at('x', 900)))).toBe('abcdx')
  expect(withAnnotation(page, at('x', 900)).total).toBe(5)
  expect(withAnnotation({ items: [], total: 0 }, at('x', null)).total).toBe(1)
})

test('al corregir la página cambia de sitio, sin contar dos veces', () => {
  const moved = withAnnotation({ items: LIST, total: 4 }, at('b', 50))
  expect(idsOf(moved)).toBe('acdb')
  expect(moved.total).toBe(4)
})

test('si va detrás de lo que ha llegado y falta por llegar, no se adelanta', () => {
  const page = { items: LIST, total: 120 }
  expect(withAnnotation(page, at('x', 900))).toEqual({ items: LIST, total: 121 })
  expect(idsOf(withAnnotation(page, at('x', 20)))).toBe('abcxd')
  expect(withAnnotation(page, at('b', 900)).total).toBe(120)
})

test('al borrar una se descuenta, y si ya no estaba no cambia nada', () => {
  const page = { items: LIST, total: 120 }
  expect(withoutAnnotation(page, 'b').total).toBe(119)
  expect(idsOf(withoutAnnotation(page, 'b'))).toBe('acd')
  expect(withoutAnnotation(page, 'z')).toEqual(page)
})

test('DOC-R015: cada persona borra las suyas, y el responsable, cualquiera', () => {
  const [own, foreign] = [anAnnotation(), anAnnotation({ is_own: false })]
  expect([canDelete(own, 'user'), canDelete(foreign, 'user')]).toEqual([true, false])
  expect([canDelete(foreign, 'owner'), canDelete(foreign, 'admin')]).toEqual([true, true])
})
