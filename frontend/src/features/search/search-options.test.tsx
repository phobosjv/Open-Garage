import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import type { UserEvent } from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'

import type { Fit } from '../../lib/api-types'
import {
  aCategory,
  aFound,
  aPage,
  aSession,
  aVehicle,
  CATEGORIES,
  failure,
  fakeApi,
  ok,
} from '../../test/fake-api'
import { renderApp } from '../../test/render-app'

const DOCUMENTS = 'POST /document-searches?limit=20&offset=0'
const VEHICLES = 'POST /vehicle-searches?limit=3&offset=0'
const CUSTOMERS = 'POST /customer-searches?limit=3&offset=0'
const PICKABLE = 'GET /vehicles?archived=false&limit=24&offset=0'
const CAR = 'GET /vehicles/coche-1'
const FITS: Fit[] = ['vehicle', 'model', 'other_engine', 'general']
const FOR_CAR = FITS.map((fit) => aFound({ id: fit, title: `Título ${fit}` }, { fit }))
const BASE = {
  'GET /sessions/current': ok(aSession()),
  [CATEGORIES]: aPage([
    aCategory({ id: 'frenos', name: 'Frenos' }),
    aCategory({ id: 'discos', name: 'Discos y pastillas', parent_id: 'frenos' }),
    aCategory(),
  ]),
  [DOCUMENTS]: aPage([aFound({})]),
  [VEHICLES]: aPage([]),
  [CUSTOMERS]: aPage([]),
  [PICKABLE]: aPage([aVehicle()]),
  [CAR]: ok(aVehicle()),
}

const button = (name: string | RegExp) => screen.getByRole('button', { name })
const boxText = () => screen.getByRole<HTMLInputElement>('searchbox').value
const region = () => screen.getByRole('region', { name: 'Resultados' })

async function search(user: UserEvent, text: string) {
  const box = await screen.findByRole('searchbox')
  await user.clear(box)
  await user.type(box, `${text}{Enter}`)
}

test('AC-011: para un coche solo se piden documentos, y al quitarlo se repite sin él', async () => {
  const api = fakeApi(BASE)
  const { user } = renderApp('/buscar')
  await user.type(await screen.findByRole('searchbox'), 'frenos')
  await user.click(button('Buscar para un coche'))
  api.reply(DOCUMENTS, aPage(FOR_CAR))
  await user.click(await screen.findByRole('button', { name: /Ibiza rojo/ }))
  await screen.findByRole('heading', { name: '4 documentos' })
  const titles = within(region()).getAllByRole('heading', { level: 3 })
  expect(titles.map(({ textContent }) => textContent)).toEqual([
    'De este coche',
    'De su modelo',
    'Mismo modelo, otro motor',
    'General',
  ])
  expect(api.sent.at(-1)?.body).toMatchObject({ text: 'frenos', vehicle_id: 'coche-1' })
  expect(api.sent.some(({ route }) => /(vehicle|customer)-searches/.test(route))).toBe(false)
  expect(document.activeElement).toBe(region())

  await user.click(button('Quitar Ibiza rojo'))
  await waitFor(() => expect(api.sent.some(({ route }) => route === VEHICLES)).toBe(true))
  expect(api.sent.at(-1)?.body).toMatchObject({ text: 'frenos', vehicle_id: null })
  expect(button('Buscar para un coche')).toBeTruthy()
})

test('sin coches, al elegir uno se dice', async () => {
  fakeApi({ ...BASE, [PICKABLE]: aPage([]) })
  const { user } = renderApp('/buscar')
  await user.click(await screen.findByRole('button', { name: 'Buscar para un coche' }))
  expect(await screen.findByText('Aún no hay ningún coche.')).toBeTruthy()
})

test('AC-115: filtrar por tipo y categoría, verlo y quitarlo', async () => {
  const api = fakeApi(BASE)
  const { user } = renderApp('/buscar')
  await user.click(await screen.findByRole('button', { name: 'Filtrar' }))
  await user.selectOptions(await screen.findByLabelText('Qué es'), 'Guía')
  await user.selectOptions(screen.getByLabelText('De qué trata'), 'Frenos, Discos y pastillas')
  await user.click(button('Ver documentos'))
  await screen.findByRole('heading', { name: '1 documento' })
  const body = { text: null, in_text: false, vehicle_id: null }
  const last = { route: DOCUMENTS, body: { ...body, kind: 'guide', category_id: 'discos' } }
  expect(api.sent.at(-1)).toEqual(last)
  expect(screen.getByText('Solo: Guía, en Frenos, Discos y pastillas')).toBeTruthy()

  const before = api.sent.length
  await user.click(button('Quitar el filtro'))
  expect(screen.queryByText(/^Solo/)).toBeNull()
  expect(screen.getByText(/Escribe qué buscas/)).toBeTruthy()
  expect(api.sent).toHaveLength(before)
})

test.each([
  ['filtro', 'Ninguno cumple el filtro.'],
  ['coche', 'Aún no hay ninguno para este coche.'],
])('AC-112: sin palabras y sin documentos, con un %s elegido', async (chosen, text) => {
  fakeApi({ ...BASE, [DOCUMENTS]: aPage([]) })
  const { user } = renderApp('/buscar')
  if (chosen === 'coche') {
    await user.click(await screen.findByRole('button', { name: 'Buscar para un coche' }))
    await user.click(await screen.findByRole('button', { name: /Ibiza rojo/ }))
  } else {
    await user.click(await screen.findByRole('button', { name: 'Filtrar' }))
    await user.selectOptions(await screen.findByLabelText('Qué es'), 'Foto')
    await user.click(button('Ver documentos'))
  }
  expect(await screen.findByText(text)).toBeTruthy()
})

test('si no llegan las categorías, los documentos se ven igual', async () => {
  fakeApi({ ...BASE, [CATEGORIES]: failure(500, 'internal_error') })
  const { user } = renderApp('/buscar')
  await search(user, 'manual')
  expect(await screen.findByText('Manual')).toBeTruthy()
  await user.click(button('Filtrar'))
  expect(within(screen.getByRole('dialog')).getByRole('alert')).toBeTruthy()
})

test('«Borrar lo escrito» vacía la caja y no busca', async () => {
  const api = fakeApi(BASE)
  const { user } = renderApp('/buscar')
  await search(user, 'manual')
  await screen.findByText('Manual de taller')
  const before = api.sent.length
  await user.click(button('Borrar lo escrito'))
  expect(boxText()).toBe('')
  expect(document.activeElement).toBe(screen.getByRole('searchbox'))
  expect(api.sent).toHaveLength(before)
  expect(screen.getByText('Manual de taller')).toBeTruthy()
})

test('AC-014 y AC-117: al volver sigue todo, sin pedirlo otra vez, y cada búsqueda es la suya', async () => {
  const api = fakeApi({ ...BASE, [VEHICLES]: aPage([aVehicle()]) })
  const { user, router } = renderApp()
  await search(user, 'ibiza')
  await user.click(await screen.findByRole('switch'))
  await screen.findByText('Manual de taller')
  vi.stubGlobal('scrollY', 730)
  await user.click(screen.getByRole('link', { name: /Ibiza rojo/ }))
  await screen.findByRole('heading', { name: 'Ibiza rojo' })
  api.reply(DOCUMENTS, aPage(FOR_CAR))
  await search(user, 'frenos')
  await screen.findByText('Título model')
  await router.navigate(-1)
  await screen.findByRole('heading', { name: 'Ibiza rojo' })

  const before = api.sent.filter(({ route }) => route.includes('-searches')).length
  vi.mocked(window.scrollTo).mockClear()
  await router.navigate(-1)
  expect(await screen.findByText('Manual de taller')).toBeTruthy()
  expect(screen.getByText('Manual, en Motor')).toBeTruthy()
  expect(boxText()).toBe('ibiza')
  expect(screen.getByRole<HTMLInputElement>('switch').checked).toBe(true)
  expect(button('Buscar para un coche')).toBeTruthy()
  expect(vi.mocked(window.scrollTo).mock.lastCall).toEqual([0, 730])
  expect(api.sent.filter(({ route }) => route.includes('-searches'))).toHaveLength(before)

  await router.navigate(2) // de una a otra, sin pasar por la ficha
  expect(await screen.findByText('Título model')).toBeTruthy()
  expect(boxText()).toBe('frenos')
})

test('AC-205: si la sesión termina al buscar, al entrar llegan los resultados', async () => {
  const closed = failure(401, 'unauthenticated')
  const api = fakeApi({
    ...BASE,
    [DOCUMENTS]: closed,
    [VEHICLES]: closed,
    [CUSTOMERS]: closed,
    'POST /sessions': ok(aSession()),
  })
  const { user } = renderApp('/buscar')
  await search(user, 'manual')
  await screen.findByRole('dialog', { name: 'Tu sesión ha terminado' })
  for (const route of [DOCUMENTS, VEHICLES, CUSTOMERS] as const) api.reply(route, BASE[route])
  await user.type(screen.getByLabelText('Contraseña'), 'una frase larga inventada')
  await user.click(button('Entrar'))
  expect(await screen.findByText('Manual de taller')).toBeTruthy()
  expect(boxText()).toBe('manual')
})

test('AC-302: si la sesión se cerró en otra pestaña, no queda nada de lo buscado', async () => {
  const api = fakeApi({ ...BASE, 'POST /sessions': ok(aSession()) })
  const { user, router } = renderApp('/buscar')
  await search(user, 'manual')
  await screen.findByText('Manual de taller')
  await router.navigate('/coches/coche-1')
  api.reply('GET /sessions/current', failure(401, 'unauthenticated'))
  fireEvent(window, Object.assign(new Event('pageshow'), { persisted: true }))
  await user.type(await screen.findByLabelText('Usuario'), 'otra')
  await user.type(screen.getByLabelText('Contraseña'), 'una frase larga inventada')
  await user.click(button('Entrar'))
  await screen.findByRole('heading', { name: 'Ibiza rojo' })
  await router.navigate(-1)
  await screen.findByRole('heading', { name: 'Buscar' })
  expect(boxText()).toBe('')
  expect(screen.queryByText('Manual de taller')).toBeNull()
})
