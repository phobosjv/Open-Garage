import { screen, within } from '@testing-library/react'
import { expect, test } from 'vitest'

import type { Fit } from '../../lib/api-types'
import {
  aCategory,
  aFound,
  aPage,
  aSession,
  aVehicle,
  CATEGORIES,
  fakeApi,
  ok,
  SHEET_DOCUMENTS,
  unreachable,
} from '../../test/fake-api'
import { renderApp } from '../../test/render-app'

const DOCUMENTS = 'POST /document-searches?limit=20&offset=0'
const BASE = {
  'GET /sessions/current': ok(aSession()),
  'GET /vehicles/coche-1': ok(aVehicle()),
  [CATEGORIES]: aPage([aCategory()]),
}
const FITS: Fit[] = ['vehicle', 'model', 'other_engine', 'general']
const FOR_CAR = [
  ...FITS.map((fit) => aFound({ id: fit, title: `Título ${fit}` }, { fit })),
  aFound({ id: 'otro', title: 'Otro general' }, { fit: 'general' }),
]
const FOR_THIS = {
  text: null,
  in_text: false,
  vehicle_id: 'coche-1',
  kind: null,
  category_id: null,
}

test('la ficha enseña lo que le sirve, con los mismos títulos que la búsqueda', async () => {
  const api = fakeApi({ ...BASE, [SHEET_DOCUMENTS]: aPage(FOR_CAR) })
  renderApp('/coches/coche-1')
  await screen.findByText('Título vehicle')
  const titles = screen.getAllByRole('heading', { level: 2 })
  expect(titles.map(({ textContent }) => textContent)).toEqual([
    'De este coche',
    'De su modelo',
    'Mismo modelo, otro motor',
    'General',
  ])
  expect(await screen.findAllByText('Manual, en Motor')).toHaveLength(5)
  expect(screen.queryByRole('button', { name: /^Ver los/ })).toBeNull()
  expect(api.sent).toContainEqual({ route: SHEET_DOCUMENTS, body: FOR_THIS })
})

test('si hay más, un botón los enseña todos en la búsqueda, con el coche ya elegido', async () => {
  const api = fakeApi({
    ...BASE,
    [SHEET_DOCUMENTS]: aPage(FOR_CAR, 12),
    [DOCUMENTS]: aPage(FOR_CAR, 12),
  })
  const { user, path } = renderApp('/coches/coche-1')
  await user.click(await screen.findByRole('button', { name: 'Ver los 12 documentos' }))
  await screen.findByRole('heading', { name: '12 documentos' })
  expect(path()).toBe('/buscar')
  expect(screen.getByRole('button', { name: 'Quitar Ibiza rojo' })).toBeTruthy()
  expect(api.sent).toContainEqual({ route: DOCUMENTS, body: FOR_THIS })
})

test('AC-011: la caja de la ficha busca para ese coche', async () => {
  const api = fakeApi({ ...BASE, [DOCUMENTS]: aPage(FOR_CAR) })
  const { user } = renderApp('/coches/coche-1')
  expect(await screen.findByText('Aún no hay ningún documento para este coche.')).toBeTruthy()
  await user.type(screen.getByRole('searchbox', { name: 'Buscar para este coche' }), 'frenos')
  await user.click(screen.getByRole('button', { name: 'Buscar' }))
  await screen.findByText('Título model')
  expect(api.sent).toContainEqual({ route: DOCUMENTS, body: { ...FOR_THIS, text: 'frenos' } })
})

test('si los documentos no llegan, la ficha se ve igual y se pueden pedir otra vez', async () => {
  const api = fakeApi({ ...BASE, [SHEET_DOCUMENTS]: unreachable })
  const { user } = renderApp('/coches/coche-1')
  const alert = await screen.findByRole('alert')
  expect(screen.getByRole('heading', { name: 'Ibiza rojo' })).toBeTruthy()
  api.reply(SHEET_DOCUMENTS, aPage(FOR_CAR))
  await user.click(within(alert).getByRole('button', { name: 'Volver a intentarlo' }))
  expect(await screen.findByText('Título general')).toBeTruthy()
})
