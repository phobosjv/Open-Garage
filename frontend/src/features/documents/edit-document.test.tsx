import { screen, waitFor, within } from '@testing-library/react'
import { expect, test } from 'vitest'

import type { DocumentResponse } from '../../lib/api-types'
import {
  aCategory,
  aDocument,
  aModel,
  aPage,
  aSession,
  aVehicle,
  CATEGORIES,
  failure,
  fakeApi,
  noContent,
  ok,
} from '../../test/fake-api'
import { renderApp } from '../../test/render-app'

const SHEET = '/documentos/documento-1'
const GET = 'GET /documents/documento-1'
const CHANGE = 'PATCH /documents/documento-1'
const LINK = 'PUT /documents/documento-1/vehicles/coche-2'
const UNLINK = 'DELETE /documents/documento-1/vehicles/coche-1'
const BRANDS = 'GET /vehicle-brands?limit=100&offset=0'
const LINKED = {
  title: 'Frenos',
  vehicle_ids: ['coche-1'],
  model_ids: ['modelo-1'],
  description: 'Página 12',
}

/** Abre la pantalla de corregir desde la ficha, que es de donde se viene. */
async function openEdit(changes: Partial<DocumentResponse> = {}, link = 'Corregir datos') {
  const other = aVehicle({ id: 'coche-2', alias: 'Vespa' })
  const found = aDocument({ ...LINKED, ...changes })
  const api = fakeApi({
    'GET /sessions/current': ok(aSession()),
    [CATEGORIES]: aPage([aCategory(), aCategory({ id: 'frenos', name: 'Frenos' })]),
    'GET /vehicles/coche-1': ok(aVehicle()),
    'GET /vehicle-models/modelo-1': ok(aModel()),
    'GET /vehicles?archived=false&limit=24&offset=0': aPage([aVehicle(), other]),
    [GET]: ok(found),
    [CHANGE]: ok(found),
    [LINK]: noContent(),
    [UNLINK]: noContent(),
    [BRANDS]: aPage([{ name: 'Citroën' }, { name: 'Suzuki' }]),
  })
  const app = renderApp(SHEET)
  await app.user.click(await screen.findByRole('link', { name: link }))
  await screen.findByRole('button', { name: 'Guardar' })
  const changesSent = () => api.sent.filter(({ route }) => !/^GET /.test(route))
  return { ...app, api, changesSent }
}

const field = (name: string) => screen.getByLabelText<HTMLInputElement>(name)
const button = (name: string | RegExp) => screen.getByRole('button', { name })
const everything = () => screen.getByRole('checkbox', { name: 'Todos los coches' })

test('AC-017: se envía solo lo que ha cambiado, y se vuelve a la ficha', async () => {
  const { user, path, changesSent } = await openEdit()
  expect(field('Título').value).toBe('Frenos')
  expect(field('Descripción').value).toBe('Página 12')
  await user.clear(field('Título'))
  await user.type(field('Título'), 'Frenos traseros')
  await user.selectOptions(field('De qué trata'), 'Frenos')
  await user.clear(field('Descripción'))
  await user.click(button(/^Quitar SEAT Ibiza/))
  await user.click(button('Quitar Ibiza rojo'))
  await user.click(button('Añadir coche'))
  await user.click(await screen.findByRole('button', { name: /^Vespa/ }))
  await user.click(button('Guardar'))
  await waitFor(() => expect(path()).toBe(SHEET))
  expect(changesSent()).toEqual([
    {
      route: CHANGE,
      body: {
        title: 'Frenos traseros',
        category_id: 'frenos',
        description: null,
        model_ids: [],
      },
    },
    { route: LINK, body: undefined },
    { route: UNLINK, body: undefined },
  ])
})

test('sin cambios no se envía nada, y quitar y volver a poner no es un cambio', async () => {
  const { user, path, changesSent } = await openEdit()
  await user.click(button('Quitar Ibiza rojo'))
  await user.click(button('Añadir coche'))
  const dialog = await screen.findByRole('dialog')
  await user.click(await within(dialog).findByRole('button', { name: /^Ibiza rojo/ }))
  await user.click(button('Guardar'))
  await waitFor(() => expect(path()).toBe(SHEET))
  expect(changesSent()).toEqual([])
})

test('AC-110: con un coche quitado, salir pregunta antes', async () => {
  const { user, path } = await openEdit()
  await user.click(button('Quitar Ibiza rojo'))
  await user.click(button('Volver'))
  expect(await screen.findByRole('dialog', { name: '¿Salir sin guardar?' })).toBeTruthy()
  expect(path()).toBe(`${SHEET}/editar`)
})

test('AC-202: lo que no vale sale junto a su campo', async () => {
  const { user, api, path } = await openEdit()
  const details = { fields: ['body.title'] }
  api.reply(CHANGE, failure(422, 'validation_error', 'El título no vale', details))
  await user.type(field('Título'), '!')
  await user.click(button('Guardar'))
  expect(await screen.findByText('El título no vale')).toBeTruthy()
  await waitFor(() => expect(document.activeElement).toBe(field('Título')))
  expect(path()).toBe(`${SHEET}/editar`)
})

test('AC-119: si falla a medias, repetirlo termina lo que falta', async () => {
  const { user, api, path } = await openEdit()
  api.reply(UNLINK, failure(503, 'service_unavailable', 'Vuelve a intentarlo'))
  await user.type(field('Título'), ' traseros')
  await user.click(button('Quitar Ibiza rojo'))
  await user.click(button('Guardar'))
  expect((await screen.findByRole('alert')).textContent).toContain('Vuelve a intentarlo')
  api.reply(UNLINK, noContent())
  await user.click(button('Guardar'))
  await waitFor(() => expect(path()).toBe(SHEET))
})

test('AC-107: de lo que comparte otro taller solo se eligen los coches propios', async () => {
  const shared = { is_own: false, is_shared: true }
  const { user, path, changesSent } = await openEdit(shared, 'Elegir mis coches')
  expect(screen.getByRole('heading', { name: 'Elegir mis coches' })).toBeTruthy()
  expect(screen.queryByLabelText('Título')).toBeNull()
  expect(screen.queryByRole('button', { name: /^Quitar SEAT Ibiza/ })).toBeNull()
  expect(screen.queryByRole('button', { name: 'Añadir modelo' })).toBeNull()
  await user.click(button('Quitar Ibiza rojo'))
  await user.click(button('Guardar'))
  await waitFor(() => expect(path()).toBe(SHEET))
  expect(changesSent()).toEqual([{ route: UNLINK, body: undefined }])
})

test('DATA-R013: al corregir uno compartido se avisa de quién lo ve', async () => {
  await openEdit({ is_shared: true })
  expect(screen.getByText(/^Lo ven todos los talleres: no pongas matrículas/)).toBeTruthy()
})

test('AC-032: al cambiar para qué coches sirve, no se puede dejar sin nada', async () => {
  const { user, path, changesSent } = await openEdit()
  await user.click(button(/^Quitar SEAT Ibiza/))
  await user.click(button('Quitar Ibiza rojo'))
  await user.click(button('Guardar'))
  expect(await screen.findByText(/^Elige para qué coches sirve/)).toBeTruthy()
  await waitFor(() => expect(document.activeElement).toBe(everything()))
  expect(changesSent()).toEqual([])
  await user.click(everything())
  await user.click(button('Guardar'))
  await waitFor(() => expect(path()).toBe(SHEET))
  expect(changesSent()).toEqual([
    { route: CHANGE, body: { is_general: true, model_ids: [] } },
    { route: UNLINK, body: undefined },
  ])
})

test('uno que ya estaba sin nada se corrige sin elegir para qué coches sirve', async () => {
  const { user, path, changesSent } = await openEdit({ vehicle_ids: [], model_ids: [] })
  await user.type(field('Título'), ' traseros')
  await user.click(button('Guardar'))
  await waitFor(() => expect(path()).toBe(SHEET))
  expect(changesSent()).toEqual([{ route: CHANGE, body: { title: 'Frenos traseros' } }])
})

test('las marcas se eligen de la lista, sin contar tildes, y se quitan', async () => {
  const { user, path, changesSent } = await openEdit({ brands: ['Suzuki'] })
  await user.click(button('Quitar Suzuki'))
  expect(document.activeElement).toBe(button('Añadir marca'))
  await user.click(button('Añadir marca'))
  const dialog = await screen.findByRole('dialog', { name: 'Elige la marca' })
  await user.type(within(dialog).getByLabelText('Marca'), 'citroen')
  expect(within(dialog).queryByRole('button', { name: 'Suzuki' })).toBeNull()
  await user.click(within(dialog).getByRole('button', { name: 'Citroën' }))
  await user.click(button('Guardar'))
  await waitFor(() => expect(path()).toBe(SHEET))
  expect(changesSent()).toEqual([{ route: CHANGE, body: { brands: ['Citroën'] } }])
})

test('«Todos los coches» quita las marcas y los modelos, y deja los coches', async () => {
  const { user, path, changesSent } = await openEdit({ brands: ['Suzuki'] })
  await user.click(everything())
  expect(screen.queryByRole('button', { name: 'Quitar Suzuki' })).toBeNull()
  expect(screen.queryByRole('button', { name: /^Quitar SEAT Ibiza/ })).toBeNull()
  expect(screen.queryByRole('button', { name: 'Añadir marca' })).toBeNull()
  expect(screen.queryByRole('button', { name: 'Añadir modelo' })).toBeNull()
  expect(button('Quitar Ibiza rojo')).toBeTruthy()
  await user.click(button('Guardar'))
  await waitFor(() => expect(path()).toBe(SHEET))
  expect(changesSent()).toEqual([
    { route: CHANGE, body: { is_general: true, brands: [], model_ids: [] } },
  ])
})
