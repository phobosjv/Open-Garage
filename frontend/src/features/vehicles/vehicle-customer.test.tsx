import { screen, waitFor, within } from '@testing-library/react'
import { expect, test } from 'vitest'

import {
  aCustomer,
  aModel,
  aPage,
  aSession,
  aVehicle,
  failure,
  fakeApi,
  ok,
  unreachable,
  type SentRequest,
} from '../../test/fake-api'
import { renderApp } from '../../test/render-app'
import { changesOf, draftOf, EMPTY_VEHICLE, isSameDraft, requestOf } from './vehicle-draft'

const CURRENT = { 'GET /sessions/current': ok(aSession()) }
const GET = 'GET /vehicles/coche-1'
const CHANGE = 'PATCH /vehicles/coche-1'
const CUSTOMERS = 'GET /customers?limit=24&offset=0'
const CUSTOMER = 'GET /customers/cliente-1'
const CREATE = 'POST /customers'
const EDIT = '/coches/coche-1/editar'

const marta = aCustomer()
const paco = aCustomer({ id: 'cliente-2', name: 'Paco, el del bar', phone: null })
const ofMarta = aVehicle({ customer_id: marta.id })
type User = ReturnType<typeof renderApp>['user']
const button = (name: string | RegExp) => screen.getByRole('button', { name })
const lastOf = (sent: SentRequest[], route: string) =>
  sent.filter((request) => request.route === route).at(-1)?.body

async function openCustomers(user: User) {
  await user.click(await screen.findByRole('button', { name: /^Cliente/ }))
  return within(await screen.findByRole('dialog', { name: 'Elige el cliente' }))
}

test('la ficha dice de quién es, y lleva a la suya', async () => {
  fakeApi({ ...CURRENT, [GET]: ok(ofMarta), [CUSTOMER]: ok(marta) })
  renderApp('/coches/coche-1')
  await screen.findByText('600 000 000')
  expect(screen.getByRole('heading', { name: 'De quién es' })).toBeTruthy()
  expect(screen.getByRole('link', { name: /^Marta/ }).getAttribute('href')).toBe(
    '/clientes/cliente-1',
  )
  const call = screen.getByRole('link', { name: 'Llamar a Marta, la de la Vespa' })
  expect(call.getAttribute('href')).toBe('tel:600000000')
})

test('si el cliente no llega, lo demás se ve; si lo han borrado, no se dice nada', async () => {
  const api = fakeApi({ ...CURRENT, [GET]: ok(ofMarta), [CUSTOMER]: unreachable })
  const { user } = renderApp('/coches/coche-1')
  await screen.findByRole('alert')
  expect(screen.getByRole('heading', { name: 'Ibiza rojo' })).toBeTruthy()
  api.reply(CUSTOMER, failure(404, 'not_found'))
  await user.click(button('Volver a intentarlo'))
  await waitFor(() => expect(screen.queryByText('De quién es')).toBeNull())
  expect(screen.queryByRole('alert')).toBeNull()
})

test('de uno sin cliente no se dice ni se pregunta nada', async () => {
  const api = fakeApi({ ...CURRENT, [GET]: ok(aVehicle()) })
  renderApp('/coches/coche-1')
  await screen.findByText('Aún no hay ningún documento para este coche.')
  expect(screen.queryByText('De quién es')).toBeNull()
  expect(api.sent.some(({ route }) => route.includes('/customers'))).toBe(false)
})

test('AC-028: al corregir un coche se crea su cliente ahí mismo', async () => {
  const api = fakeApi({
    ...CURRENT,
    [GET]: ok(aVehicle()),
    [CUSTOMERS]: aPage([]),
    [CREATE]: ok(marta, 201),
    [CHANGE]: ok(ofMarta),
    [CUSTOMER]: ok(marta),
  })
  const { user, path } = renderApp(EDIT)
  await user.type(await screen.findByLabelText('Color'), 'Rojo')
  const list = await openCustomers(user)
  await list.findByText('Aún no hay ningún cliente.')
  expect(list.queryByRole('button', { name: 'Quitar el cliente' })).toBeNull()
  await user.click(list.getByRole('button', { name: 'No está: crear cliente' }))
  await user.type(screen.getByLabelText('Nombre o alias'), 'Marta, la de la Vespa')
  await user.type(screen.getByLabelText('Teléfono'), '600 000 000')
  await user.click(button('Crear cliente'))
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect(button(/^Cliente/).textContent).toBe('Marta, la de la Vespa')
  expect(screen.getByLabelText<HTMLInputElement>('Color').value).toBe('Rojo')
  expect(lastOf(api.sent, CREATE)).toMatchObject({ phone: '600 000 000', notes: null })

  api.reply(GET, ok(ofMarta))
  await user.click(button('Guardar'))
  await screen.findByRole('heading', { name: 'De quién es' })
  expect(path()).toBe('/coches/coche-1')
  expect(lastOf(api.sent, CHANGE)).toEqual({ color: 'Rojo', customer_id: 'cliente-1' })
})

test('se elige otro de la lista', async () => {
  const api = fakeApi({
    ...CURRENT,
    [GET]: ok(ofMarta),
    [CUSTOMER]: ok(marta),
    [CUSTOMERS]: aPage([marta, paco]),
    [CHANGE]: ok(ofMarta),
  })
  const { user } = renderApp(EDIT)
  const list = await openCustomers(user)
  expect(list.queryByRole('link')).toBeNull()
  await user.click(await list.findByRole('button', { name: 'Paco, el del bar' }))
  expect(button(/^Cliente/).textContent).toBe('Paco, el del bar')
  await user.click(button('Guardar'))
  await waitFor(() => expect(lastOf(api.sent, CHANGE)).toEqual({ customer_id: 'cliente-2' }))
})

test('se le quita, y entonces el coche no es de nadie', async () => {
  const api = fakeApi({
    ...CURRENT,
    [GET]: ok(ofMarta),
    [CUSTOMER]: ok(marta),
    [CUSTOMERS]: aPage([marta]),
    [CHANGE]: ok(aVehicle()),
  })
  const { user } = renderApp(EDIT)
  const list = await openCustomers(user)
  await user.click(list.getByRole('button', { name: 'Quitar el cliente' }))
  expect(button(/^Cliente/).textContent).toBe('Elige de quién es')
  await user.click(button('Guardar'))
  await waitFor(() => expect(lastOf(api.sent, CHANGE)).toEqual({ customer_id: null }))
})

test('volver a la lista no borra lo escrito del nuevo', async () => {
  fakeApi({ ...CURRENT, [CUSTOMERS]: aPage([paco]) })
  const { user } = renderApp('/coches/nuevo')
  const list = await openCustomers(user)
  await user.click(list.getByRole('button', { name: 'No está: crear cliente' }))
  await user.type(screen.getByLabelText('Nombre o alias'), 'Rosa')
  await user.click(button('Volver a la lista'))
  await screen.findByText('Paco, el del bar')
  await user.click(button('No está: crear cliente'))
  expect(screen.getByLabelText<HTMLInputElement>('Nombre o alias').value).toBe('Rosa')
})

test('si han borrado el elegido, sale junto a él y no se pierde nada', async () => {
  const message = 'No se encontró el cliente'
  fakeApi({
    ...CURRENT,
    [GET]: ok(aVehicle()),
    [CUSTOMERS]: aPage([marta]),
    [CHANGE]: failure(422, 'validation_error', message, { fields: ['body.customer_id'] }),
  })
  const { user } = renderApp(EDIT)
  await user.type(await screen.findByLabelText('Notas'), 'Una nota')
  const list = await openCustomers(user)
  await user.click(await list.findByRole('button', { name: /^Marta/ }))
  await user.click(button('Guardar'))
  await screen.findByText(message)
  expect(document.activeElement).toBe(button(/^Cliente/))
  expect(screen.getByLabelText<HTMLInputElement>('Notas').value).toBe('Una nota')
})

test('CUS-R006: si lo borran antes de abrir el formulario, el coche ya no es de nadie', async () => {
  const api = fakeApi({
    ...CURRENT,
    [GET]: ok(ofMarta),
    [CUSTOMER]: failure(404, 'not_found'),
    [CHANGE]: ok(aVehicle()),
  })
  const { user, path } = renderApp(EDIT)
  await waitFor(() => expect(button(/^Cliente/).textContent).toBe('Elige de quién es'))
  await user.click(button('Guardar'))
  await waitFor(() => expect(path()).toBe('/coches/coche-1'))
  expect(lastOf(api.sent, CHANGE)).toBeUndefined()
})

test('al añadir un coche, su cliente va con lo demás', () => {
  const draft = { ...EMPTY_VEHICLE, alias: 'La Vespa', model: aModel(), customer: marta }
  expect(requestOf(draft).customer_id).toBe('cliente-1')
  expect(requestOf({ ...draft, customer: null }).customer_id).toBeUndefined()
})

test('del cliente solo cuenta si es otro', () => {
  const draft = draftOf(ofMarta, marta)
  expect(changesOf(ofMarta, draft)).toEqual({})
  expect(changesOf(ofMarta, { ...draft, customer: null })).toEqual({ customer_id: null })
  expect(isSameDraft(draft, { ...draft, customer: { ...marta } })).toBe(true)
  expect(isSameDraft(draft, { ...draft, customer: paco })).toBe(false)
  expect(isSameDraft(draft, { ...draft, customer: null })).toBe(false)
})
