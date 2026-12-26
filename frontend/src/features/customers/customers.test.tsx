import { screen, waitFor, within } from '@testing-library/react'
import { expect, test } from 'vitest'

import {
  aCustomer,
  aFound,
  anAdminSession,
  aPage,
  aSession,
  aVehicle,
  failure,
  fakeApi,
  noContent,
  ok,
  unreachable,
} from '../../test/fake-api'
import { renderApp } from '../../test/render-app'

const SESSION = 'GET /sessions/current'
const CURRENT = { [SESSION]: ok(aSession()) }
const OWNER = {
  [SESSION]: ok(aSession({ account: { id: 'marta', username: 'marta', role: 'owner' } })),
}
const LIST = 'GET /customers?limit=24&offset=0'
const NEXT = 'GET /customers?limit=24&offset=2'
const GET = 'GET /customers/cliente-1'
const DELETE = 'DELETE /customers/cliente-1'
const vehiclesOf = (archived: boolean, offset = 0) =>
  `GET /vehicles?customer_id=cliente-1&archived=${archived}&limit=24&offset=${offset}`
const NO_VEHICLES = { [vehiclesOf(false)]: aPage([]), [vehiclesOf(true)]: aPage([]) }
const PAGE = '/clientes/cliente-1'

const paco = aCustomer({ id: 'cliente-2', name: 'Paco, el del bar', phone: null })
const button = (name: string) => screen.getByRole('button', { name })
const link = (name: string | RegExp) => screen.getByRole('link', { name })
const rows = () => within(screen.getByRole('list')).getAllByRole('listitem')

test('desde el menú se llega a la lista, con un botón para llamar a quien tiene teléfono', async () => {
  fakeApi({ ...CURRENT, [LIST]: aPage([aCustomer(), paco]) })
  const { user, path } = renderApp()
  await user.click(await screen.findByRole('button', { name: 'Menú' }))
  await user.click(link('Tus clientes'))
  expect(path()).toBe('/clientes')
  await screen.findByText('600 000 000')
  expect(link('Llamar a Marta, la de la Vespa').getAttribute('href')).toBe('tel:600000000')
  expect(within(rows()[1]!).getAllByRole('link')).toHaveLength(1)
  expect(link('Paco, el del bar').getAttribute('href')).toBe('/clientes/cliente-2')
  expect(link('Añadir cliente').getAttribute('href')).toBe('/clientes/nuevo')
})

test('sin clientes lo dice', async () => {
  fakeApi({ ...CURRENT, [LIST]: aPage([]) })
  renderApp('/clientes')
  expect(await screen.findByText('Aún no hay ningún cliente.')).toBeTruthy()
  expect(link('Añadir cliente')).toBeTruthy()
})

test('AC-101: «Ver más» trae los siguientes, y el teclado va al primero nuevo', async () => {
  const rosa = aCustomer({ id: 'cliente-3', name: 'Rosa' })
  fakeApi({ ...CURRENT, [LIST]: aPage([aCustomer(), paco], 3), [NEXT]: aPage([rosa], 3) })
  const { user } = renderApp('/clientes')
  await user.click(await screen.findByRole('button', { name: 'Ver más' }))
  await waitFor(() => expect(rows()).toHaveLength(3))
  expect(document.activeElement).toBe(rows()[2])
  expect(screen.queryByRole('button', { name: 'Ver más' })).toBeNull()
})

test('la ficha enseña lo que se sabe y sus coches, con los archivados al final', async () => {
  const old = aVehicle({ id: 'coche-2', alias: 'El 205', is_archived: true })
  fakeApi({
    ...CURRENT,
    [GET]: ok(aCustomer({ notes: 'Llamar\npor la tarde' })),
    [vehiclesOf(false)]: aPage([aVehicle()]),
    [vehiclesOf(true)]: aPage([old]),
  })
  renderApp(PAGE)
  await screen.findByRole('heading', { name: 'Marta, la de la Vespa' })
  // El nombre no llega al historial del navegador (WEB-R002).
  expect(document.title).toBe('Cliente - Open Garage')
  expect(screen.getByText('600 000 000')).toBeTruthy()
  expect(link('Llamar a Marta, la de la Vespa')).toBeTruthy()
  expect(screen.getByText(/por la tarde/).textContent).toBe('Llamar\npor la tarde')
  await screen.findByText('Ibiza rojo')
  expect(rows().map(({ textContent }) => textContent)).toEqual([
    'Ibiza rojo SEAT Ibiza 1.9 diésel',
    'El 205 SEAT Ibiza 1.9 diésel, archivado',
  ])
  expect(link('Corregir datos').getAttribute('href')).toBe(`${PAGE}/editar`)
})

test('los archivados esperan a que se hayan visto todos los activos', async () => {
  const cars = ['uno', 'dos', 'tres', 'cuatro'].map((id) =>
    aVehicle({ id, alias: id, is_archived: id === 'tres' || id === 'cuatro' }),
  )
  fakeApi({
    ...CURRENT,
    [GET]: ok(aCustomer()),
    [vehiclesOf(false)]: aPage([cars[0]], 2),
    [vehiclesOf(true)]: aPage([cars[2]], 2),
    [vehiclesOf(false, 1)]: aPage([cars[1]], 2),
    [vehiclesOf(false, 3)]: aPage([], 2),
    [vehiclesOf(true, 1)]: aPage([cars[3]], 2),
  })
  const { user } = renderApp(PAGE)
  await screen.findByText('uno')
  expect(rows()).toHaveLength(1)
  await user.click(button('Ver más'))
  await waitFor(() => expect(rows()).toHaveLength(3))
  await user.click(button('Ver más'))
  await waitFor(() => expect(rows()).toHaveLength(4))
  expect(rows().map((row) => row.querySelector('strong')?.textContent)).toEqual([
    'uno',
    'dos',
    'tres',
    'cuatro',
  ])
  expect(screen.queryByRole('button', { name: 'Ver más' })).toBeNull()
})

test('AC-029: el responsable ve qué coches se quedan sin él antes de borrarlo', async () => {
  const old = aVehicle({ id: 'coche-2', alias: 'El 205', is_archived: true })
  const api = fakeApi({
    ...OWNER,
    [LIST]: aPage([aCustomer(), paco]),
    [GET]: ok(aCustomer()),
    [vehiclesOf(false)]: aPage([aVehicle()]),
    [vehiclesOf(true)]: aPage([old]),
    [DELETE]: noContent(),
  })
  const { user, path } = renderApp('/clientes')
  await user.click(await screen.findByRole('link', { name: /^Marta/ }))
  await screen.findByText('Ibiza rojo')
  await user.click(button('Borrar cliente'))
  const question = within(screen.getByRole('dialog', { name: '¿Borrar este cliente?' }))
  expect(question.getByText(/las notas de «Marta, la de la Vespa»/)).toBeTruthy()
  expect(question.getByText(/Conservan la matrícula, el alias y las notas/)).toBeTruthy()
  const left = question.getAllByRole('listitem').map(({ textContent }) => textContent)
  expect(left).toEqual(['Ibiza rojo', 'El 205, archivado'])

  await user.click(question.getByRole('button', { name: 'No borrarlo' }))
  expect(api.sent.some(({ route }) => route === DELETE)).toBe(false)
  await user.click(button('Borrar cliente'))
  api.reply(LIST, aPage([paco]))
  await user.click(button('Borrar'))
  await waitFor(() => expect(path()).toBe('/clientes'))
  await screen.findByText('Paco, el del bar')
  expect(screen.queryByText('Marta, la de la Vespa')).toBeNull()
})

test('si no tiene coches, al borrarlo no se habla de ellos', async () => {
  fakeApi({ [SESSION]: ok(anAdminSession()), [GET]: ok(aCustomer()), ...NO_VEHICLES })
  const { user } = renderApp(PAGE)
  await screen.findByText(/Aún no tiene ninguno/)
  await user.click(button('Borrar cliente'))
  expect(screen.getByRole('dialog').textContent).not.toMatch(/coche/i)
})

test('si no llegan sus coches, al borrarlo se avisa igual', async () => {
  fakeApi({ ...OWNER, [GET]: ok(aCustomer()), [vehiclesOf(false)]: unreachable })
  const { user } = renderApp(PAGE)
  await screen.findByRole('alert')
  await user.click(button('Borrar cliente'))
  const question = within(screen.getByRole('dialog'))
  expect(question.getByText(/se quedan en el taller, sin cliente/)).toBeTruthy()
  expect(question.getByRole('alert').textContent).toContain('No hay conexión')
})

test('borrar uno que ya no está no es un fallo, y otro sí se dice', async () => {
  const api = fakeApi({
    ...OWNER,
    ...NO_VEHICLES,
    [GET]: ok(aCustomer()),
    [LIST]: aPage([]),
    [DELETE]: unreachable,
  })
  const { user, path } = renderApp(PAGE)
  await user.click(await screen.findByRole('button', { name: 'Borrar cliente' }))
  await user.click(button('Borrar'))
  const question = within(screen.getByRole('dialog'))
  expect((await question.findByRole('alert')).textContent).toContain('No hay conexión')
  expect(path()).toBe(PAGE)
  api.reply(DELETE, failure(404, 'not_found', 'No se encontró el cliente'))
  await user.click(button('Borrar'))
  await waitFor(() => expect(path()).toBe('/clientes'))
})

test('AC-122: a una cuenta corriente no se le ofrece borrarlo', async () => {
  fakeApi({ ...CURRENT, ...NO_VEHICLES, [GET]: ok(aCustomer()) })
  renderApp(PAGE)
  await screen.findByText(/Aún no tiene ninguno/)
  expect(link('Corregir datos')).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'Borrar cliente' })).toBeNull()
})

test('DATA-R014: al volver a una búsqueda, el que se ha borrado ya no sale', async () => {
  const FOUND = 'POST /customer-searches?limit=3&offset=0'
  const api = fakeApi({
    ...OWNER,
    ...NO_VEHICLES,
    [FOUND]: aPage([aCustomer()]),
    'POST /vehicle-searches?limit=3&offset=0': aPage([]),
    'POST /document-searches?limit=20&offset=0': aPage([aFound({})]),
    [GET]: ok(aCustomer()),
    [DELETE]: noContent(),
  })
  const { user, path } = renderApp('/buscar')
  await user.type(await screen.findByRole('searchbox'), 'vespa{Enter}')
  await user.click(await screen.findByRole('link', { name: /^Marta/ }))
  expect(path()).toBe(PAGE)
  await user.click(await screen.findByRole('button', { name: 'Borrar cliente' }))
  api.reply(FOUND, aPage([]))
  await user.click(button('Borrar'))
  await waitFor(() => expect(path()).toBe('/buscar'))
  await screen.findByText('Manual de taller')
  expect(screen.queryByText('Marta, la de la Vespa')).toBeNull()
})

test('AC-208: uno que no existe lo dice, y no pregunta por sus coches', async () => {
  const api = fakeApi({
    ...CURRENT,
    [GET]: failure(404, 'not_found', 'No se encontró el cliente'),
  })
  renderApp(PAGE)
  expect((await screen.findByRole('alert')).textContent).toContain('No se encontró el cliente')
  expect(api.sent.map(({ route }) => route)).toEqual([SESSION, GET])
})

test('AC-304: un cliente que parece código se lee tal cual', async () => {
  const name = '<img src=x onerror=alert(1)>'
  fakeApi({ ...CURRENT, ...NO_VEHICLES, [GET]: ok(aCustomer({ name, notes: '<b>nota</b>' })) })
  renderApp(PAGE)
  await screen.findByRole('heading', { name })
  expect(screen.getByText('<b>nota</b>')).toBeTruthy()
  expect(document.querySelector('main img, main b')).toBeNull()
})
