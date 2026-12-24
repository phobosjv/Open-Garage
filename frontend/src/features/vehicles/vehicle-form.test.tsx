import { screen, waitFor, within } from '@testing-library/react'
import { expect, test } from 'vitest'

import {
  aModel,
  aPage,
  aSession,
  aVehicle,
  failure,
  fakeApi,
  ok,
  type SentRequest,
} from '../../test/fake-api'
import { renderApp } from '../../test/render-app'

const CURRENT = { 'GET /sessions/current': ok(aSession()) }
const FIND = 'GET /vehicle-models?q=ibiza&limit=20&offset=0'
const BRANDS = { 'GET /vehicle-brands?limit=100': aPage([{ name: 'SEAT' }]) }
const CREATE = 'POST /vehicles'
const GET = 'GET /vehicles/coche-1'
const CHANGE = 'PATCH /vehicles/coche-1'
const CREATE_MODEL = 'POST /vehicle-models'

type User = ReturnType<typeof renderApp>['user']
const button = (name: string | RegExp) => screen.getByRole('button', { name })
const field = (name: string) => screen.getByLabelText<HTMLInputElement>(name)
const lastOf = (sent: SentRequest[], route: string) =>
  sent.filter((request) => request.route === route).at(-1)?.body

async function openModels(user: User) {
  await user.click(await screen.findByRole('button', { name: /^Modelo/ }))
  return within(await screen.findByRole('dialog'))
}

async function fillModel(user: User) {
  const dialog = await openModels(user)
  await user.click(dialog.getByRole('button', { name: 'No está: crear modelo' }))
  const form = within(await screen.findByRole('dialog', { name: 'Modelo nuevo' }))
  await user.type(form.getByLabelText('Marca'), 'seat')
  await user.type(form.getByLabelText('Modelo'), 'Ibiza')
  await user.type(form.getByLabelText('Primer año'), '1999')
  await user.selectOptions(form.getByLabelText('Combustible'), 'Diésel')
  await user.type(form.getByLabelText('Cilindrada'), '1896')
  await user.type(form.getByLabelText('Potencia'), '90')
  await user.click(form.getByRole('button', { name: 'Crear modelo' }))
  return form
}

test('AC-005: añade un coche de un modelo que ya está', async () => {
  const api = fakeApi({
    ...CURRENT,
    [FIND]: aPage([aModel()]),
    [CREATE]: ok(aVehicle(), 201),
    [GET]: ok(aVehicle()),
  })
  const { user, path } = renderApp('/coches/nuevo')
  await user.type(await screen.findByLabelText('Alias'), 'Ibiza rojo')
  const dialog = await openModels(user)
  await user.type(dialog.getByLabelText('Marca, modelo o motor'), 'ibiza')
  await user.click(await dialog.findByRole('button', { name: /SEAT Ibiza, 1999 a 2002/ }))
  expect(button(/^Modelo/).textContent).toContain('1.9 diésel, 90 CV')
  expect(screen.queryByRole('dialog')).toBeNull()

  await user.type(field('Kilómetros'), '214.000')
  await user.click(button('Guardar'))
  await screen.findByRole('heading', { name: 'Ibiza rojo' })
  expect(path()).toBe('/coches/coche-1')
  const expected = { alias: 'Ibiza rojo', model_id: 'modelo-1', mileage_km: 214000, plate: null }
  expect(lastOf(api.sent, CREATE)).toMatchObject(expected)
})

test('sin modelo avisa junto a él, sin preguntar al servidor', async () => {
  const api = fakeApi(CURRENT)
  const { user } = renderApp('/coches/nuevo')
  await user.type(await screen.findByLabelText('Alias'), 'Ibiza rojo')
  await user.click(button('Guardar'))
  const model = button(/^Modelo/)
  await waitFor(() => expect(document.activeElement).toBe(model))
  const notes = document.getElementById(model.getAttribute('aria-describedby') ?? '')
  expect(notes?.textContent).toBe('Elige el modelo del coche')
  expect(lastOf(api.sent, CREATE)).toBeUndefined()
})

test('AC-006: crea el modelo sin salir, y el alias sigue escrito', async () => {
  const api = fakeApi({ ...CURRENT, ...BRANDS, [CREATE_MODEL]: ok(aModel(), 201) })
  const { user } = renderApp('/coches/nuevo')
  await user.type(await screen.findByLabelText('Alias'), 'Ibiza rojo')
  await fillModel(user)
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect(button(/^Modelo/).textContent).toContain('SEAT Ibiza')
  expect(field('Alias').value).toBe('Ibiza rojo')
  expect(lastOf(api.sent, CREATE_MODEL)).toMatchObject({
    kind: 'car',
    brand: 'seat',
    year_to: null,
  })
})

test('AC-006: si el modelo ya existía, ofrece usarlo', async () => {
  fakeApi({
    ...CURRENT,
    ...BRANDS,
    [CREATE_MODEL]: failure(409, 'conflict', 'Ese modelo ya existe', { existing_id: 'modelo-1' }),
    'GET /vehicle-models/modelo-1': ok(aModel()),
  })
  const { user } = renderApp('/coches/nuevo')
  const form = await fillModel(user)
  expect((await form.findByRole('alert')).textContent).toContain('SEAT Ibiza, 1999 a 2002')
  await user.click(form.getByRole('button', { name: 'Usar ese modelo' }))
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(button(/^Modelo/).textContent).toContain('SEAT Ibiza')
})

test('volver a buscar un modelo no borra lo escrito del nuevo', async () => {
  fakeApi({ ...CURRENT, ...BRANDS })
  const { user } = renderApp('/coches/nuevo')
  const dialog = await openModels(user)
  await user.click(dialog.getByRole('button', { name: 'No está: crear modelo' }))
  await user.type(field('Marca'), 'Pegaso')
  await user.click(button('Volver a buscar'))
  await user.click(button('No está: crear modelo'))
  expect(field('Marca').value).toBe('Pegaso')
})

test('AC-007: corregir solo envía lo que cambia', async () => {
  const api = fakeApi({ ...CURRENT, [GET]: ok(aVehicle({ mileage_km: 214000 })) })
  const { user, path } = renderApp('/coches/coche-1/editar')
  const mileage = await screen.findByLabelText<HTMLInputElement>('Kilómetros')
  expect(mileage.value).toBe('214000')
  await user.clear(mileage)
  await user.type(mileage, '215300')
  api.reply(CHANGE, ok(aVehicle({ mileage_km: 215300 })))
  api.reply(GET, ok(aVehicle({ mileage_km: 215300 })))
  await user.click(button('Guardar'))
  await screen.findByText('215.300')
  expect(lastOf(api.sent, CHANGE)).toEqual({ mileage_km: 215300 })
  expect(path()).toBe('/coches/coche-1')
})

test('guardar sin haber cambiado nada vuelve a la ficha sin pedir nada', async () => {
  const api = fakeApi({ ...CURRENT, [GET]: ok(aVehicle()) })
  const { user, path } = renderApp('/coches/coche-1/editar')
  await user.click(await screen.findByRole('button', { name: 'Guardar' }))
  await waitFor(() => expect(path()).toBe('/coches/coche-1'))
  expect(lastOf(api.sent, CHANGE)).toBeUndefined()
})

test('AC-202: lo que rechaza el servidor sale en su campo y no se pierde nada', async () => {
  const message = 'Ya tienes un coche con ese VIN, pero está archivado'
  const taken = failure(409, 'conflict', message, { fields: ['body.vin'], existing_id: 'otro' })
  fakeApi({ ...CURRENT, [GET]: ok(aVehicle()), [CHANGE]: taken })
  const { user } = renderApp('/coches/coche-1/editar')
  await user.type(await screen.findByLabelText('VIN'), 'VSSZZZ6KZ1R000001')
  await user.type(field('Notas'), 'Una nota')
  await user.click(button('Guardar'))
  await screen.findByText(message)
  expect(document.activeElement).toBe(field('VIN'))
  expect(field('Notas').value).toBe('Una nota')
  expect(button('Guardar').hasAttribute('disabled')).toBe(false)
})

test('AC-110: con cambios pregunta antes de salir', async () => {
  fakeApi(CURRENT)
  const { user, path } = renderApp('/coches/nuevo')
  await user.type(await screen.findByLabelText('Alias'), 'Ibiza')
  await user.click(button('Volver'))
  await screen.findByRole('dialog', { name: '¿Salir sin guardar?' })
  await user.click(button('Seguir aquí'))
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(field('Alias').value).toBe('Ibiza')

  await user.click(button('Volver'))
  await user.click(button('Salir sin guardar'))
  await waitFor(() => expect(path()).toBe('/'))
})

test('AC-110: sin cambios no pregunta, ni al cerrar la pestaña', async () => {
  fakeApi(CURRENT)
  const { user, path } = renderApp('/coches/nuevo')
  const alias = await screen.findByLabelText('Alias')
  const isAsked = () => !window.dispatchEvent(new Event('beforeunload', { cancelable: true }))
  await user.type(alias, 'Ibiza')
  expect(isAsked()).toBe(true)
  await user.clear(alias)
  expect(isAsked()).toBe(false)
  await user.click(button('Volver'))
  await waitFor(() => expect(path()).toBe('/'))
})
