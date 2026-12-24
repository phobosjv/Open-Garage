import { screen, waitFor, within } from '@testing-library/react'
import type { UserEvent } from '@testing-library/user-event'
import { expect, test } from 'vitest'

import {
  aCategory,
  aCustomer,
  aFound,
  aPage,
  aSession,
  aVehicle,
  CATEGORIES,
  failure,
  fakeApi,
  HOME_VEHICLES,
  ok,
  unreachable,
} from '../../test/fake-api'
import { renderApp } from '../../test/render-app'

const DOCUMENTS = 'POST /document-searches?limit=20&offset=0'
const VEHICLES = 'POST /vehicle-searches?limit=3&offset=0'
const CUSTOMERS = 'POST /customer-searches?limit=3&offset=0'
const NOTHING_CHOSEN = {
  text: null,
  in_text: false,
  vehicle_id: null,
  kind: null,
  category_id: null,
}
const BASE = {
  'GET /sessions/current': ok(aSession()),
  [CATEGORIES]: aPage([aCategory()]),
  [DOCUMENTS]: aPage([aFound({})]),
  [VEHICLES]: aPage([]),
  [CUSTOMERS]: aPage([]),
}

const button = (name: string | RegExp) => screen.getByRole('button', { name })
const headings = () =>
  within(screen.getByRole('region', { name: 'Resultados' }))
    .getAllByRole('heading')
    .map(({ textContent }) => textContent)

async function search(user: UserEvent, text: string) {
  const box = await screen.findByRole('searchbox')
  await user.clear(box)
  await user.type(box, `${text}{Enter}`)
}

test('AC-010: desde el inicio, tres grupos, y nada de lo escrito en ninguna dirección', async () => {
  const api = fakeApi({
    ...BASE,
    [VEHICLES]: aPage([aVehicle({ alias: 'La Vespa' })]),
    [CUSTOMERS]: aPage([aCustomer()]),
  })
  const { user, path, router } = renderApp()
  await search(user, '  vespa ')
  await screen.findByRole('heading', { name: '1 documento' })
  expect(headings()).toEqual(['1 coche', '1 cliente', '1 documento'])
  expect(screen.getByRole('link', { name: /La Vespa/ }).getAttribute('href')).toBe(
    '/coches/coche-1',
  )
  expect(screen.getByText('600 000 000')).toBeTruthy()
  const call = screen.getByRole('link', { name: 'Llamar a Marta, la de la Vespa' })
  expect(call.getAttribute('href')).toBe('tel:600000000')
  expect(screen.getByText('Manual, en Motor')).toBeTruthy()
  await waitFor(() =>
    expect(screen.getByRole('status').textContent).toBe('1 coche, 1 cliente y 1 documento'),
  )

  expect(path()).toBe('/buscar')
  expect(JSON.stringify(router.state.location)).not.toContain('vespa')
  const asked = api.sent.filter(({ route }) => route.includes('-searches'))
  expect(asked).toEqual([
    { route: VEHICLES, body: { text: 'vespa' } },
    { route: CUSTOMERS, body: { text: 'vespa' } },
    { route: DOCUMENTS, body: { ...NOTHING_CHOSEN, text: 'vespa' } },
  ])
})

test('AC-112: sin palabras ni nada elegido, no se pide nada', async () => {
  const api = fakeApi(BASE)
  const { user, path } = renderApp()
  await search(user, '   ')
  expect(path()).toBe('/')
  const here = renderApp('/buscar')
  await here.user.click((await screen.findAllByRole('button', { name: 'Buscar' })).at(-1)!)
  expect(screen.getByText(/Escribe qué buscas, o elige un coche o un filtro/)).toBeTruthy()
  expect(api.sent.filter(({ route }) => route.includes('-searches'))).toEqual([])
})

test('AC-102: con dos búsquedas seguidas, solo cuenta la segunda', async () => {
  let answerFirst: (response: Response) => void = () => {}
  const slow = new Promise<Response>((resolve) => (answerFirst = resolve))
  const api = fakeApi({ ...BASE, [DOCUMENTS]: () => slow })
  const { user } = renderApp('/buscar')
  await search(user, 'primera')
  api.reply(DOCUMENTS, aPage([aFound({ title: 'De la segunda' })]))
  await search(user, 'segunda')
  await screen.findByText('De la segunda')
  answerFirst(aPage([aFound({ title: 'De la primera' })]))
  await slow
  await new Promise((resolve) => setTimeout(resolve))
  expect(screen.queryByText('De la primera')).toBeNull()
  expect(screen.getByText('De la segunda')).toBeTruthy()
})

test('AC-103: si un grupo falla lo dice en su sitio, y se puede repetir', async () => {
  const api = fakeApi({
    ...BASE,
    [VEHICLES]: aPage([aVehicle()]),
    [CUSTOMERS]: failure(500, 'internal_error', 'x', { request_id: 'abc-1' }),
  })
  const { user } = renderApp('/buscar')
  await search(user, 'ibiza')
  await screen.findByText('Manual de taller')
  expect(headings()).toEqual(['1 coche', 'Clientes', '1 documento'])
  expect(screen.getByRole('alert').textContent).toContain('abc-1')
  api.reply(CUSTOMERS, aPage([aCustomer()]))
  await user.click(button('Volver a intentarlo'))
  await screen.findByRole('heading', { name: '1 cliente' })
  expect(screen.queryByRole('alert')).toBeNull()
})

test('AC-203: si no contesta nadie, un solo aviso, que lo repite todo', async () => {
  const failing = { [DOCUMENTS]: unreachable, [VEHICLES]: unreachable, [CUSTOMERS]: unreachable }
  const api = fakeApi({ ...BASE, ...failing })
  const { user } = renderApp('/buscar')
  await search(user, 'ibiza')
  await waitFor(() => expect(screen.getAllByRole('alert')).toHaveLength(1))
  expect(screen.getByRole('alert').textContent).toContain('No hay conexión')
  api.reply(DOCUMENTS, aPage([aFound({})]))
  api.reply(VEHICLES, aPage([aVehicle()]))
  api.reply(CUSTOMERS, aPage([aCustomer()]))
  await user.click(button('Volver a intentarlo'))
  await waitFor(() => expect(headings()).toEqual(['1 coche', '1 cliente', '1 documento']))
})

test('AC-202: lo que no vale se dice una vez, junto a la caja, con el teclado en ella', async () => {
  const wrong = failure(422, 'validation_error', 'Escribe alguna letra o número', {
    fields: ['body.text'],
  })
  fakeApi({ ...BASE, [DOCUMENTS]: wrong, [VEHICLES]: wrong, [CUSTOMERS]: wrong })
  const { user } = renderApp('/buscar')
  await search(user, '---')
  await screen.findByText('Escribe alguna letra o número')
  const box = screen.getByRole('searchbox', { description: 'Escribe alguna letra o número' })
  expect(document.activeElement).toBe(box)
  expect(box.getAttribute('aria-invalid')).toBe('true')
  expect(screen.queryByRole('alert')).toBeNull()
  expect(screen.queryByRole('button', { name: 'Filtrar' })).toBeNull()
})

test('AC-013: si solo está dentro, dice cuántos son y los enseña con un toque', async () => {
  const none = { items: [], total: 0, limit: 20, offset: 0 }
  const api = fakeApi({ ...BASE, [DOCUMENTS]: ok({ ...none, inside_total: 3 }) })
  const { user } = renderApp('/buscar')
  await search(user, 'retén')
  await screen.findByText('Ningún documento se llama así, pero 3 lo tienen dentro.')
  expect(screen.getByText('Tampoco hay coches ni clientes con esas palabras.')).toBeTruthy()
  await user.click(button('Ver los 3 documentos'))
  expect(screen.getByRole<HTMLInputElement>('switch').checked).toBe(true)
  const body = { ...NOTHING_CHOSEN, text: 'retén', in_text: true }
  await waitFor(() => expect(api.sent.at(-1)).toEqual({ route: DOCUMENTS, body }))

  api.reply(DOCUMENTS, ok({ ...none, inside_total: 1 }))
  await user.click(screen.getByRole('switch'))
  expect(await screen.findByRole('button', { name: 'Ver el documento' })).toBeTruthy()
  expect(screen.getByText(/pero 1 lo tiene dentro/)).toBeTruthy()
})

test.each([
  [0, false, 'Ninguno con esas palabras, tampoco dentro.'],
  [null, true, 'Ninguno con esas palabras.'],
])('sin resultados (dentro: %s) se dice hasta dónde se ha mirado', async (total, inside, text) => {
  const none = { items: [], total: 0, limit: 20, offset: 0, inside_total: total }
  fakeApi({ ...BASE, [DOCUMENTS]: ok(none) })
  const { user } = renderApp('/buscar')
  if (inside) await user.click(await screen.findByRole('switch'))
  await search(user, 'nada')
  expect(await screen.findByText(text)).toBeTruthy()
})

test('AC-012 y AC-304: el trozo encontrado, con su página, y siempre como texto', async () => {
  const fragments = [
    { text: '<b>el</b> ', is_match: false },
    { text: 'par', is_match: true },
    { text: ' de la ', is_match: false },
    { text: '<img src=x onerror=alert(1)>', is_match: true },
  ]
  const matches = [
    { source: 'annotation' as const, page: null, fragments: [{ text: 'culata', is_match: true }] },
    { source: 'page' as const, page: 42, fragments },
  ]
  const found = aFound({ title: '<i>Manual</i>' }, { match_count: 2, matches })
  fakeApi({ ...BASE, [DOCUMENTS]: aPage([found]) })
  const { user } = renderApp('/buscar')
  await search(user, 'par culata')
  const item = await screen.findByRole('listitem')
  expect(
    within(item)
      .getAllByRole('mark')
      .map((mark) => mark.textContent),
  ).toEqual(['culata', 'par', '<img src=x onerror=alert(1)>'])
  expect(within(item).getByText('Anotación:').parentElement?.textContent).toBe('Anotación: culata')
  expect(item.textContent).toContain('pág. 42<b>el</b> par de la <img')
  expect(within(item).getByText('<i>Manual</i>')).toBeTruthy()
  expect(item.querySelector('img, i, p b')).toBeNull()
})

test('AC-101: «Ver todos» trae los demás coches', async () => {
  const cars = [1, 2, 3, 4, 5].map((n) => aVehicle({ id: `coche-${n}`, alias: `Ibiza ${n}` }))
  const next = 'POST /vehicle-searches?limit=24&offset=3'
  const last = { ...cars[4]!, is_archived: true }
  const api = fakeApi({
    ...BASE,
    [VEHICLES]: aPage(cars.slice(0, 3), 5),
    [next]: aPage([cars[3], last], 5),
  })
  const { user } = renderApp('/buscar')
  await search(user, 'ibiza')
  await user.click(await screen.findByRole('button', { name: 'Ver todos' }))
  const fourth = await screen.findByRole('link', { name: /Ibiza 4/ })
  expect(document.activeElement).toBe(fourth)
  expect(screen.getByRole('link', { name: /Ibiza 5.*, archivado/ })).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'Ver todos' })).toBeNull()
  expect(api.sent.at(-1)).toEqual({ route: next, body: { text: 'ibiza' } })
})

test('el fallo de «Ver más» no pasa a la búsqueda siguiente', async () => {
  const api = fakeApi({
    ...BASE,
    [DOCUMENTS]: aPage([aFound({})], 40),
    'POST /document-searches?limit=20&offset=1': unreachable,
  })
  const { user } = renderApp('/buscar')
  await search(user, 'una')
  await user.click(await screen.findByRole('button', { name: 'Ver más' }))
  await screen.findByRole('alert')
  api.reply(DOCUMENTS, aPage([aFound({ title: 'Otro' })], 40))
  await search(user, 'otra')
  await screen.findByText('Otro')
  expect(screen.queryByRole('alert')).toBeNull()
})

test('AC-116: el navegador no apunta lo que se escribe ni lo manda a un corrector', async () => {
  fakeApi({ ...BASE, [HOME_VEHICLES]: aPage([]) })
  renderApp()
  const box = await screen.findByRole('searchbox')
  expect(box.getAttribute('autocomplete')).toBe('off')
  expect(box.getAttribute('spellcheck')).toBe('false')
  expect(box.getAttribute('name')).toBeNull()
})
