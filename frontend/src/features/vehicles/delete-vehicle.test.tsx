import { screen, waitFor, within } from '@testing-library/react'
import { expect, test } from 'vitest'

import {
  aPage,
  aSession,
  aVehicle,
  failure,
  fakeApi,
  noContent,
  ok,
  SHEET_DOCUMENTS,
} from '../../test/fake-api'
import { renderApp } from '../../test/render-app'

const SESSION = 'GET /sessions/current'
const OWNER = {
  [SESSION]: ok(aSession({ account: { id: 'marta', username: 'marta', role: 'owner' } })),
}
const GET = 'GET /vehicles/coche-1'
const DELETE = 'DELETE /vehicles/coche-1'
const ARCHIVED = 'GET /vehicles?archived=true&limit=24&offset=0'
const PAGE = '/coches/coche-1'
const NAME = 'Eliminar para siempre'

const old = aVehicle({ is_archived: true })
const button = (name: string) => screen.getByRole('button', { name })
const dialog = () => within(screen.getByRole('dialog'))

test('AC-030: dice qué se pierde y qué va a la papelera, y al confirmar desaparece', async () => {
  const photo_url = '/api/v1/vehicles/coche-1/photo?v=1'
  const api = fakeApi({
    ...OWNER,
    [ARCHIVED]: aPage([old]),
    [GET]: ok({ ...old, photo_url }),
    [DELETE]: noContent(),
  })
  const { user, path } = renderApp('/coches/archivados')
  await user.click(await screen.findByRole('link', { name: /Ibiza rojo/ }))
  await user.click(await screen.findByRole('button', { name: NAME }))
  expect(screen.getByRole('dialog', { name: '¿Eliminar este coche para siempre?' })).toBeTruthy()
  expect(dialog().getByText(/los datos de «Ibiza rojo» y su foto/)).toBeTruthy()
  expect(dialog().getByText(/que solo eran de este coche van a la papelera/)).toBeTruthy()
  await user.click(dialog().getByRole('button', { name: 'Dejarlo archivado' }))
  expect(api.sent.some(({ route }) => route === DELETE)).toBe(false)

  await user.click(button(NAME))
  api.reply(ARCHIVED, aPage([]))
  await user.click(dialog().getByRole('button', { name: NAME }))
  await screen.findByText('No hay ningún coche archivado.')
  expect(path()).toBe('/coches/archivados')
})

test('sin foto, no se habla de ella', async () => {
  fakeApi({ ...OWNER, [GET]: ok(old) })
  const { user } = renderApp(PAGE)
  await user.click(await screen.findByRole('button', { name: NAME }))
  expect(dialog().getByText(/los datos de «Ibiza rojo»\. No se puede deshacer/)).toBeTruthy()
})

test('VEH-R008: solo se ofrece en uno archivado, y nada más archivarlo también', async () => {
  fakeApi({ ...OWNER, [GET]: ok(aVehicle()), 'PATCH /vehicles/coche-1': ok(old) })
  const { user } = renderApp(PAGE)
  await user.click(await screen.findByRole('button', { name: 'Más opciones' }))
  expect(screen.queryByRole('button', { name: NAME })).toBeNull()
  await user.click(button('Archivar'))
  await screen.findByRole('button', { name: NAME })
  expect(button('Deshacer')).toBeTruthy()
})

test('AC-122: a una cuenta corriente no se le ofrece', async () => {
  fakeApi({ [SESSION]: ok(aSession()), [GET]: ok(old) })
  renderApp(PAGE)
  expect(await screen.findByRole('button', { name: 'Recuperar' })).toBeTruthy()
  expect(screen.queryByRole('button', { name: NAME })).toBeNull()
})

test('si lo han recuperado mientras tanto, lo dice; si ya lo han eliminado, se da por hecho', async () => {
  const message = 'Archívalo antes de eliminarlo'
  const api = fakeApi({
    ...OWNER,
    [GET]: ok(old),
    [ARCHIVED]: aPage([]),
    [DELETE]: failure(409, 'conflict', message),
  })
  const { user, path } = renderApp(PAGE)
  await user.click(await screen.findByRole('button', { name: NAME }))
  await user.click(dialog().getByRole('button', { name: NAME }))
  expect((await dialog().findByRole('alert')).textContent).toBe(message)
  expect(path()).toBe(PAGE)
  api.reply(DELETE, failure(404, 'not_found', 'No se encontró el coche'))
  await user.click(dialog().getByRole('button', { name: NAME }))
  await waitFor(() => expect(path()).toBe('/coches/archivados'))
})

test('al volver a una búsqueda, ni el coche ni sus documentos salen', async () => {
  const VEHICLES = 'POST /vehicle-searches?limit=3&offset=0'
  const DOCUMENTS = 'POST /document-searches?limit=20&offset=0'
  const api = fakeApi({
    ...OWNER,
    [VEHICLES]: aPage([old]),
    'POST /customer-searches?limit=3&offset=0': aPage([]),
    [DOCUMENTS]: aPage([]),
    [SHEET_DOCUMENTS]: aPage([]),
    [GET]: ok(old),
    [DELETE]: noContent(),
  })
  const { user, path } = renderApp('/buscar')
  await user.type(await screen.findByRole('searchbox'), 'ibiza{Enter}')
  await user.click(await screen.findByRole('link', { name: /Ibiza rojo/ }))
  await user.click(await screen.findByRole('button', { name: NAME }))
  const asked = () => api.sent.filter(({ route }) => route === DOCUMENTS).length
  const before = asked()
  api.reply(VEHICLES, aPage([]))
  await user.click(dialog().getByRole('button', { name: NAME }))
  await waitFor(() => expect(path()).toBe('/buscar'))
  await waitFor(() => expect(asked()).toBe(before + 1))
  expect(screen.queryByText('Ibiza rojo')).toBeNull()
})
