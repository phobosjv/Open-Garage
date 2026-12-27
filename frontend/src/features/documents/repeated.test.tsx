import { screen, waitFor, within } from '@testing-library/react'
import { expect, test } from 'vitest'

import type { DocumentResponse } from '../../lib/api-types'
import {
  aCategory,
  aDocument,
  aFile,
  aModel,
  aPage,
  aSession,
  aVehicle,
  CATEGORIES,
  failure,
  fakeApi,
  noContent,
  ok,
  UPLOAD,
} from '../../test/fake-api'
import { renderApp } from '../../test/render-app'

const EXISTING = 'GET /documents/repetido'
const CHANGE = 'PATCH /documents/repetido'
const LINK = 'PUT /documents/repetido/vehicles/coche-1'
const MODELS = 'GET /vehicle-models?q=ibiza&limit=20&offset=0'

/** Sube uno que ya está, desde la ficha de un coche. */
async function uploadRepeated(changes: Partial<DocumentResponse> = {}, withModel = false) {
  const existing = aDocument({ id: 'repetido', title: 'El que ya estaba', ...changes })
  const details = { fields: ['body.file'], existing_id: 'repetido' }
  const api = fakeApi({
    'GET /sessions/current': ok(aSession()),
    'GET /document-settings': ok({ max_upload_mb: 200 }),
    [CATEGORIES]: aPage([aCategory()]),
    'GET /vehicles/coche-1': ok(aVehicle()),
    'GET /vehicle-models/viejo': ok(aModel({ id: 'viejo' })),
    [MODELS]: aPage([aModel()]),
    [UPLOAD]: failure(409, 'conflict', 'Ya tienes ese documento', details),
    [EXISTING]: ok(existing),
    [CHANGE]: ok(existing),
    [LINK]: noContent(),
  })
  const app = renderApp('/coches/coche-1')
  const { user } = app
  await user.click(await screen.findByRole('link', { name: 'Subir documento' }))
  const input = await screen.findByLabelText<HTMLInputElement>('Elegir un fichero')
  await user.upload(input, aFile('frenos.pdf'))
  await user.selectOptions(screen.getByLabelText('Qué es'), 'Manual')
  await user.selectOptions(screen.getByLabelText('De qué trata'), 'Motor')
  if (withModel) {
    await user.click(screen.getByRole('button', { name: 'Añadir modelo' }))
    await user.type(screen.getByLabelText('Marca, modelo o motor'), 'ibiza')
    await user.click(await screen.findByRole('button', { name: /SEAT Ibiza/ }))
  }
  await user.click(screen.getByRole('button', { name: 'Subir documento' }))
  const notice = await screen.findByRole('group', { name: 'Ya tienes ese documento' })
  const sentChanges = () => api.sent.filter(({ route }) => route === CHANGE || route === LINK)
  return { ...app, api, notice, sentChanges }
}

const nameOfActions = (notice: HTMLElement) =>
  within(notice)
    .getAllByRole('button')
    .map(({ textContent }) => textContent)

test('AC-106: se ofrece ver el que ya existe, y vincularlo al coche', async () => {
  const { user, path, notice, sentChanges } = await uploadRepeated()
  expect(notice.textContent).toContain('Ya tienes ese documento:El que ya estaba')
  expect(nameOfActions(notice)).toEqual(['Vincularlo a Ibiza rojo', 'Ver el documento'])
  await waitFor(() => expect(document.activeElement).toBe(notice))
  // Subirlo otra vez daría lo mismo.
  expect(screen.queryByRole('button', { name: 'Subir documento' })).toBeNull()
  await user.click(screen.getByRole('button', { name: 'Vincularlo a Ibiza rojo' }))
  await waitFor(() => expect(path()).toBe('/documentos/repetido'))
  expect(sentChanges()).toEqual([{ route: LINK, body: undefined }])
})

test('AC-106: verlo no cambia nada, ni pregunta si salir', async () => {
  const { user, path, sentChanges } = await uploadRepeated()
  await user.click(screen.getByRole('button', { name: 'Ver el documento' }))
  await waitFor(() => expect(path()).toBe('/documentos/repetido'))
  expect(sentChanges()).toEqual([])
})

test('al elegir otro fichero se puede subir', async () => {
  const { user } = await uploadRepeated()
  const input = screen.getByLabelText<HTMLInputElement>('Elegir otro')
  await user.upload(input, aFile('otro.pdf'))
  expect(await screen.findByRole('button', { name: 'Subir documento' })).toBeTruthy()
  expect(screen.queryByRole('group', { name: 'Ya tienes ese documento' })).toBeNull()
})

test('si ya era de ese coche, solo se puede ver', async () => {
  const { notice } = await uploadRepeated({ vehicle_ids: ['coche-1'] })
  expect(nameOfActions(notice)).toEqual(['Ver el documento'])
})

test('AC-106: si está en la papelera, se recupera y se vincula', async () => {
  const { user, path, sentChanges } = await uploadRepeated({ is_trashed: true })
  await user.click(screen.getByRole('button', { name: 'Recuperarlo y vincularlo a Ibiza rojo' }))
  await waitFor(() => expect(path()).toBe('/documentos/repetido'))
  // Primero se recupera: en la papelera no se puede vincular.
  expect(sentChanges()).toEqual([
    { route: CHANGE, body: { is_trashed: false } },
    { route: LINK, body: undefined },
  ])
})

test('un modelo se añade a los que ya tenía', async () => {
  const { user, path, sentChanges } = await uploadRepeated({ model_ids: ['viejo'] }, true)
  await user.click(screen.getByRole('button', { name: 'Vincularlo a los 2 que has elegido' }))
  await waitFor(() => expect(path()).toBe('/documentos/repetido'))
  expect(sentChanges()).toEqual([
    { route: CHANGE, body: { model_ids: ['viejo', 'modelo-1'] } },
    { route: LINK, body: undefined },
  ])
})

test('a uno general no se le añaden modelos: ya sirve para todos (DOC-R002)', async () => {
  const { user, path, sentChanges } = await uploadRepeated({ is_general: true }, true)
  await user.click(screen.getByRole('button', { name: 'Vincularlo a Ibiza rojo' }))
  await waitFor(() => expect(path()).toBe('/documentos/repetido'))
  expect(sentChanges()).toEqual([{ route: LINK, body: undefined }])
})

test('AC-107: a uno de otro taller solo se le pueden añadir los coches propios', async () => {
  const shared = { is_own: false, is_shared: true }
  const { notice } = await uploadRepeated(shared, true)
  expect(nameOfActions(notice)).toEqual(['Vincularlo a Ibiza rojo', 'Ver el documento'])
})

test('si vincularlo falla, se dice ahí mismo y se puede repetir', async () => {
  const { user, api, path } = await uploadRepeated()
  api.reply(LINK, failure(409, 'conflict', 'Recupera antes el documento'))
  const link = screen.getByRole('button', { name: 'Vincularlo a Ibiza rojo' })
  await user.click(link)
  expect(await screen.findByText(/Recupera antes el documento/)).toBeTruthy()
  api.reply(LINK, noContent())
  await user.click(link)
  await waitFor(() => expect(path()).toBe('/documentos/repetido'))
})
