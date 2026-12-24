import { expect, test } from 'vitest'

import { aCategory, aPage, fakeApi } from '../test/fake-api'
import { categoryPath, loadCategories } from './categories'
import { describeDocument } from './documents'
import { phoneText } from './search'

const TREE = [
  aCategory({ id: 'frenos', name: 'Frenos' }),
  aCategory({ id: 'discos', name: 'Discos', parent_id: 'frenos' }),
]

test('el árbol de categorías se pide entero aunque no quepa en una página', async () => {
  const api = fakeApi({
    'GET /categories?limit=100&offset=0': aPage([TREE[0]], 2),
    'GET /categories?limit=100&offset=1': aPage([TREE[1]], 2),
  })
  expect(await loadCategories()).toEqual(TREE)
  expect(api.sent).toHaveLength(2)
})

test('si entre medias se borra una categoría, no se queda pidiendo para siempre', async () => {
  fakeApi({
    'GET /categories?limit=100&offset=0': aPage([TREE[0]], 2),
    'GET /categories?limit=100&offset=1': aPage([], 2),
  })
  expect(await loadCategories()).toEqual([TREE[0]])
})

test('una categoría se nombra con las que tiene por encima', () => {
  expect(categoryPath('discos', TREE)).toBe('Frenos, Discos')
  expect(categoryPath('frenos', TREE)).toBe('Frenos')
  expect(categoryPath('otra', TREE)).toBe('')
})

test('de un documento se dice qué es y de qué trata, si se sabe', () => {
  expect(describeDocument({ kind: 'datasheet', category_id: 'discos' }, TREE)).toBe(
    'Ficha técnica, en Discos',
  )
  expect(describeDocument({ kind: 'photo', category_id: 'otra' }, TREE)).toBe('Foto')
})

test.each([
  ['600000000', '600 000 000'],
  ['+34600000000', '+34 600 000 000'],
  ['+4915112345678', '+4915112345678'],
  ['112233', '112233'],
])('el teléfono %s se lee como %s', (phone, text) => {
  expect(phoneText(phone)).toBe(text)
})
