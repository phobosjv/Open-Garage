import { screen, waitFor } from '@testing-library/react'
import { expect, test } from 'vitest'

import { aCustomer, aPage, aSession, failure, fakeApi, ok } from '../../test/fake-api'
import { renderApp } from '../../test/render-app'

const CURRENT = { 'GET /sessions/current': ok(aSession()) }
const CREATE = 'POST /customers'
const GET = 'GET /customers/cliente-1'
const CHANGE = 'PATCH /customers/cliente-1'
const VEHICLES = {
  'GET /vehicles?customer_id=cliente-1&archived=false&limit=24&offset=0': aPage([]),
  'GET /vehicles?customer_id=cliente-1&archived=true&limit=24&offset=0': aPage([]),
}
const PAGE = '/clientes/cliente-1'

const button = (name: string) => screen.getByRole('button', { name })
const field = (name: string) => screen.getByLabelText<HTMLInputElement>(name)

test('CUS-R001: pide el nombre, el teléfono y las notas, y nada más', async () => {
  const api = fakeApi({
    ...CURRENT,
    ...VEHICLES,
    [CREATE]: ok(aCustomer(), 201),
    [GET]: ok(aCustomer()),
  })
  const { user, path } = renderApp('/clientes/nuevo')
  const name = await screen.findByLabelText('Nombre o alias')
  expect(screen.getAllByRole('textbox')).toHaveLength(3)
  await user.type(name, 'Marta, la de la Vespa')
  await user.type(field('Teléfono'), '600 000 000')
  await user.click(button('Guardar'))
  await screen.findByRole('heading', { name: 'Marta, la de la Vespa' })
  expect(path()).toBe(PAGE)
  expect(api.sent.find(({ route }) => route === CREATE)?.body).toEqual({
    name: 'Marta, la de la Vespa',
    phone: '600 000 000',
    notes: null,
  })
})

test('tras añadirlo, «Volver» no lleva otra vez al formulario', async () => {
  fakeApi({
    ...CURRENT,
    ...VEHICLES,
    'GET /customers?limit=24&offset=0': aPage([aCustomer()]),
    [CREATE]: ok(aCustomer(), 201),
    [GET]: ok(aCustomer()),
  })
  const { user, path } = renderApp('/clientes')
  await user.click(await screen.findByRole('link', { name: 'Añadir cliente' }))
  await user.type(await screen.findByLabelText('Nombre o alias'), 'Marta, la de la Vespa')
  await user.click(button('Guardar'))
  await screen.findByRole('heading', { name: 'Marta, la de la Vespa' })
  await user.click(button('Volver'))
  await waitFor(() => expect(path()).toBe('/clientes'))
})

test('el navegador no recuerda sus datos ni los manda a un corrector', async () => {
  fakeApi(CURRENT)
  renderApp('/clientes/nuevo')
  await screen.findByLabelText('Nombre o alias')
  for (const box of screen.getAllByRole('textbox')) {
    expect(box.getAttribute('autocomplete')).toBe('off')
    expect(box.getAttribute('spellcheck')).toBe('false')
  }
  expect(field('Teléfono').type).toBe('tel')
})

test('AC-202: un teléfono que no vale se dice junto a él, y no se pierde nada', async () => {
  const message = 'El teléfono debe tener entre 6 y 15 cifras'
  fakeApi({
    ...CURRENT,
    [CREATE]: failure(422, 'validation_error', message, { fields: ['body.phone'] }),
  })
  const { user } = renderApp('/clientes/nuevo')
  await user.type(await screen.findByLabelText('Nombre o alias'), 'Paco')
  await user.type(field('Teléfono'), '12')
  await user.click(button('Guardar'))
  await screen.findByText(message)
  expect(document.activeElement).toBe(field('Teléfono'))
  expect(field('Nombre o alias').value).toBe('Paco')
})

test('AC-029: corregir solo envía lo que cambia, y vaciar un dato lo borra', async () => {
  const before = aCustomer({ notes: 'Llamar por la tarde' })
  const api = fakeApi({ ...CURRENT, ...VEHICLES, [GET]: ok(before), [CHANGE]: ok(before) })
  const { user, path } = renderApp(`${PAGE}/editar`)
  await user.clear(await screen.findByLabelText('Teléfono'))
  await user.type(field('Notas'), ', o el sábado')
  api.reply(GET, ok(aCustomer({ phone: null, notes: 'Llamar por la tarde, o el sábado' })))
  await user.click(button('Guardar'))
  await screen.findByText('Llamar por la tarde, o el sábado')
  expect(path()).toBe(PAGE)
  expect(api.sent.find(({ route }) => route === CHANGE)?.body).toEqual({
    phone: null,
    notes: 'Llamar por la tarde, o el sábado',
  })
})

test('guardar sin haber cambiado nada vuelve a la ficha sin pedir nada', async () => {
  const api = fakeApi({ ...CURRENT, ...VEHICLES, [GET]: ok(aCustomer()) })
  const { user, path } = renderApp(`${PAGE}/editar`)
  await user.click(await screen.findByRole('button', { name: 'Guardar' }))
  await waitFor(() => expect(path()).toBe(PAGE))
  expect(api.sent.some(({ route }) => route === CHANGE)).toBe(false)
})

test('AC-128: si otra persona lo ha borrado, lo dice y lo escrito sigue ahí', async () => {
  const gone = failure(404, 'not_found', 'No se encontró el cliente')
  fakeApi({ ...CURRENT, [GET]: ok(aCustomer()), [CHANGE]: gone })
  const { user, path } = renderApp(`${PAGE}/editar`)
  await user.type(await screen.findByLabelText('Notas'), 'Una nota larga')
  await user.click(button('Guardar'))
  expect((await screen.findByRole('alert')).textContent).toBe('No se encontró el cliente')
  expect(field('Notas').value).toBe('Una nota larga')
  expect(path()).toBe(`${PAGE}/editar`)
})

test('AC-110: con cambios pregunta antes de salir, y sin ellos no', async () => {
  fakeApi({ ...CURRENT, 'GET /customers?limit=24&offset=0': aPage([]) })
  const { user, path } = renderApp('/clientes/nuevo')
  await user.type(await screen.findByLabelText('Notas'), 'x')
  await user.click(button('Volver'))
  await screen.findByRole('dialog', { name: '¿Salir sin guardar?' })
  await user.click(button('Seguir aquí'))
  await user.clear(field('Notas'))
  await user.click(button('Volver'))
  await waitFor(() => expect(path()).toBe('/clientes'))
})

test('al corregir uno, la búsqueda de la que se venía se repite', async () => {
  const FOUND = 'POST /customer-searches?limit=3&offset=0'
  const changed = aCustomer({ phone: '611111111' })
  const api = fakeApi({
    ...CURRENT,
    ...VEHICLES,
    [FOUND]: aPage([aCustomer()]),
    'POST /vehicle-searches?limit=3&offset=0': aPage([]),
    'POST /document-searches?limit=20&offset=0': aPage([]),
    [GET]: ok(aCustomer()),
    [CHANGE]: ok(changed),
  })
  const { user } = renderApp('/buscar')
  await user.type(await screen.findByRole('searchbox'), 'vespa{Enter}')
  await user.click(await screen.findByRole('link', { name: /^Marta/ }))
  await user.click(await screen.findByRole('link', { name: 'Corregir datos' }))
  await user.clear(await screen.findByLabelText('Teléfono'))
  await user.type(field('Teléfono'), '611111111')
  api.reply(GET, ok(changed))
  api.reply(FOUND, aPage([changed]))
  await user.click(button('Guardar'))
  await screen.findByText('611 111 111')
  await user.click(button('Volver'))
  await screen.findByRole('searchbox')
  await screen.findByText('611 111 111')
  expect(screen.queryByText('600 000 000')).toBeNull()
})
