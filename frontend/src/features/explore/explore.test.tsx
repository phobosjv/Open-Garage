import { act, screen, waitFor, within } from '@testing-library/react'
import { expect, test } from 'vitest'

import {
  aCategory,
  aDocument,
  aFile,
  aPage,
  aSession,
  CATEGORIES,
  failure,
  fakeApi,
  ok,
  unreachable,
} from '../../test/fake-api'
import { renderApp } from '../../test/render-app'

const TREE = [
  aCategory({ id: 'frenos', name: 'Frenos' }),
  aCategory({ id: 'discos', name: 'Discos y pastillas', parent_id: 'frenos' }),
  aCategory({ id: 'ceramicos', name: 'Cerámicos', parent_id: 'discos' }),
  aCategory({ id: 'motor', name: 'Motor' }),
]
const counts = (filter = '') => `GET /category-document-counts?${filter}limit=100&offset=0`
const documents = (id: string, filter = '', offset = 0) =>
  `GET /documents?category_id=${id}&${filter}limit=20&offset=${offset}`
const totals = (found: Record<string, number>) =>
  aPage(Object.entries(found).map(([category_id, total]) => ({ category_id, total })))

const LATIGUILLOS = aDocument({ id: 'latiguillos', title: 'Latiguillos', category_id: 'frenos' })
const PASTILLAS = aDocument({ id: 'pastillas', title: 'Pastillas', category_id: 'discos' })
const REPLIES = {
  'GET /sessions/current': ok(aSession()),
  [CATEGORIES]: aPage(TREE),
  [counts()]: totals({ frenos: 12_000, discos: 1 }),
  [counts('own=true&')]: totals({ frenos: 1 }),
  [counts('shared=true&')]: totals({}),
  [documents('frenos')]: aPage([PASTILLAS, LATIGUILLOS]),
  [documents('frenos', 'own=true&')]: aPage([LATIGUILLOS]),
  [documents('frenos', 'shared=true&')]: aPage([]),
  [documents('discos')]: aPage([PASTILLAS]),
  [documents('discos', 'own=true&')]: aPage([]),
  [documents('ceramicos')]: aPage([]),
  [documents('motor')]: aPage([]),
  'GET /documents/pastillas': ok(PASTILLAS),
  'GET /documents/pastillas/annotations?limit=100&offset=0': aPage([]),
}

function open(path: string, replies: Record<string, Parameters<typeof fakeApi>[0][string]> = {}) {
  const api = fakeApi({ ...REPLIES, ...replies })
  return { api, ...renderApp(path) }
}

const title = () => screen.getByRole('heading', { level: 1 }).textContent
const link = (name: string | RegExp) => screen.getByRole('link', { name })
const choose = (name: string) => screen.getByRole<HTMLInputElement>('radio', { name })
const shown = (list: string) =>
  within(screen.getByRole('list', { name: list }))
    .getAllByRole('link')
    .map((one) => one.getAttribute('aria-label'))
const trail = () =>
  within(screen.getByRole('navigation', { name: 'Camino' }))
    .getAllByRole('link')
    .map((one) => one.textContent)

test('AC-027: el número suma las subcategorías, y dentro está todo', async () => {
  const { api, user } = open('/explorar')
  await screen.findByRole('link', { name: 'Frenos 12.000 documentos' })
  // La vacía sale igual, y las subcategorías no se mezclan con las principales.
  expect(shown('Categorías')).toEqual(['Frenos 12.000 documentos', 'Motor 0 documentos'])

  await user.click(link(/^Frenos/))
  await screen.findByRole('heading', { name: '2 documentos' })
  expect(title()).toBe('Frenos')
  expect(document.activeElement?.textContent).toBe('Frenos')
  expect(shown('Subcategorías')).toEqual(['Discos y pastillas 1 documento'])
  expect(link(/^Latiguillos/).textContent).toContain('Manual, en Frenos')
  expect(link(/^Pastillas/).textContent).toContain('Manual, en Discos y pastillas')

  await user.click(link(/^Discos y pastillas/))
  await screen.findByRole('heading', { name: '1 documento' })
  expect(document.activeElement?.textContent).toBe('Discos y pastillas')
  expect(screen.queryByRole('link', { name: /^Latiguillos/ })).toBeNull()
  expect(trail()).toEqual(['Explorar', 'Frenos'])
  await user.click(link(/^Cerámicos/))
  expect(trail()).toEqual(['Explorar', 'Frenos', 'Discos y pastillas'])
  expect(screen.queryByRole('list', { name: 'Subcategorías' })).toBeNull()

  await user.click(link('Frenos'))
  await screen.findByRole('heading', { name: '2 documentos' })
  await user.click(link('Explorar'))
  expect(title()).toBe('Explorar')
  // Al moverse por el árbol no se vuelve a pedir.
  expect(api.sent.filter(({ route }) => route === CATEGORIES)).toHaveLength(1)
  expect(api.sent.filter(({ route }) => route === counts())).toHaveLength(1)
})

test('«De quién» cambia los números y la lista, y sigue elegido al moverse', async () => {
  const { user, router } = open('/explorar')
  await screen.findByRole('link', { name: 'Frenos 12.000 documentos' })
  expect(choose('Todos').checked).toBe(true)
  await user.click(choose('De tu taller'))
  await screen.findByRole('link', { name: 'Frenos 1 documento' })
  expect(document.activeElement).toBe(choose('De tu taller'))

  await user.click(link(/^Frenos/))
  await screen.findByRole('link', { name: /^Latiguillos/ })
  expect(choose('De tu taller').checked).toBe(true)
  expect(screen.queryByRole('link', { name: /^Pastillas/ })).toBeNull()
  await user.click(link(/^Discos y pastillas/))
  await screen.findByText('Tu taller aún no tiene ninguno en esta categoría.')

  // En cada paso, lo que estaba elegido en él.
  await user.click(choose('Todos'))
  await user.click(await screen.findByRole('link', { name: /^Pastillas/ }))
  await screen.findByRole('heading', { level: 1, name: 'Pastillas' })
  await act(() => router.navigate(-1))
  await screen.findByRole('link', { name: /^Pastillas/ })
  expect(choose('Todos').checked).toBe(true)
  await act(() => router.navigate(-1))
  await screen.findByRole('link', { name: /^Latiguillos/ })
  expect(choose('De tu taller').checked).toBe(true)
  expect(router.state.location.search).toBe('')
  await user.click(link('Explorar'))
  expect(choose('De tu taller').checked).toBe(true)
})

test('AC-126: una vacía lo dice, y ofrece subir uno con ella elegida', async () => {
  const { user, path } = open('/explorar/motor', {
    'GET /document-settings': ok({ max_upload_mb: 200 }),
  })
  await screen.findByText('Aún no hay ninguno en esta categoría.')
  await user.click(link('Subir documento'))
  expect(path()).toBe('/documentos/subir')
  await user.upload(await screen.findByLabelText('Elegir un fichero'), aFile('culata.pdf'))
  expect(screen.getByLabelText<HTMLSelectElement>('De qué trata').value).toBe('motor')
})

test('si la categoría se ha borrado mientras tanto, se elige otra al subirlo', async () => {
  const { api, user } = open('/explorar/motor', {
    'GET /document-settings': ok({ max_upload_mb: 200 }),
  })
  const upload = await screen.findByRole('link', { name: 'Subir documento' })
  api.reply(CATEGORIES, aPage(TREE.slice(0, 1)))
  await user.click(upload)
  await user.upload(await screen.findByLabelText('Elegir un fichero'), aFile('culata.pdf'))
  expect(screen.getByLabelText<HTMLSelectElement>('De qué trata').value).toBe('')
})

test('si no hay ninguno compartido, no ofrece subir uno: sería solo del taller', async () => {
  const { user } = open('/explorar/frenos')
  await user.click(await screen.findByRole('radio', { name: 'Compartidos' }))
  await screen.findByText('No hay ninguno compartido en esta categoría.')
  await screen.findByRole('link', { name: 'Discos y pastillas 0 documentos' })
  expect(screen.queryByRole('link', { name: 'Subir documento' })).toBeNull()
})

test('«Buscar aquí» lleva a la búsqueda con la categoría ya elegida', async () => {
  const SEARCH = 'POST /document-searches?limit=20&offset=0'
  const { api, user, path } = open('/explorar/discos', { [SEARCH]: aPage([]) })
  await user.click(await screen.findByRole('button', { name: 'Buscar aquí' }))
  await screen.findByText('Solo: Frenos, Discos y pastillas')
  expect(path()).toBe('/buscar')
  const body = api.sent.find(({ route }) => route === SEARCH)?.body
  expect(body).toMatchObject({ category_id: 'discos', text: null })
})

test('«Ver más» trae los siguientes', async () => {
  const { user } = open('/explorar/frenos', {
    [documents('frenos', '', 0)]: aPage([PASTILLAS], 2),
    [documents('frenos', '', 1)]: aPage([LATIGUILLOS], 2),
  })
  await user.click(await screen.findByRole('button', { name: 'Ver más' }))
  await screen.findByRole('link', { name: /^Latiguillos/ })
  expect(link(/^Pastillas/)).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'Ver más' })).toBeNull()
})

test('sin los números se puede explorar igual, y se pueden volver a pedir', async () => {
  const { api, user } = open('/explorar', { [counts()]: unreachable })
  expect((await screen.findByRole('alert')).textContent).toContain('No hay conexión')
  expect(link('Frenos')).toBeTruthy()
  api.reply(counts(), totals({ motor: 3 }))
  await user.click(screen.getByRole('button', { name: 'Volver a intentarlo' }))
  await screen.findByRole('link', { name: 'Motor 3 documentos' })
  expect(screen.queryByRole('alert')).toBeNull()
})

test('si falla el árbol, lo dice y se puede repetir', async () => {
  const { api, user } = open('/explorar/frenos', {
    [CATEGORIES]: failure(500, 'internal_error'),
  })
  await screen.findByRole('alert')
  api.reply(CATEGORIES, aPage(TREE))
  await user.click(screen.getByRole('button', { name: 'Volver a intentarlo' }))
  await waitFor(() => expect(title()).toBe('Frenos'))
})

test('si la categoría ya no existe, lleva a todas', async () => {
  const { api, user } = open('/explorar/inventada')
  await screen.findByText('Esta categoría ya no existe.')
  expect(api.sent.some(({ route }) => route.startsWith('GET /documents'))).toBe(false)
  await user.click(link('Ver todas las categorías'))
  expect(await screen.findByRole('link', { name: /^Motor/ })).toBeTruthy()
})

test('un árbol y unos números de más de una página se piden enteros', async () => {
  const many = Array.from({ length: 101 }, (_, index) =>
    aCategory({ id: `c${index}`, name: `Categoría ${index}` }),
  )
  const total = many.map(({ id }) => ({ category_id: id, total: 1 }))
  open('/explorar', {
    [CATEGORIES]: aPage(many.slice(0, 100), 101),
    'GET /categories?limit=100&offset=100': aPage(many.slice(100), 101),
    [counts()]: aPage(total.slice(0, 100), 101),
    'GET /category-document-counts?limit=100&offset=100': aPage(total.slice(100), 101),
  })
  expect(await screen.findByRole('link', { name: 'Categoría 100 1 documento' })).toBeTruthy()
})

test('se llega desde el inicio y desde el menú', async () => {
  const { user, path, router } = open('/')
  await user.click(await screen.findByRole('link', { name: 'Explorar por categorías' }))
  expect(path()).toBe('/explorar')
  await act(() => router.navigate(-1))
  await user.click(await screen.findByRole('button', { name: 'Menú' }))
  await user.click(link('Explorar'))
  expect(path()).toBe('/explorar')
})
