import { screen, waitFor, within } from '@testing-library/react'
import { expect, test } from 'vitest'

import type { DocumentResponse, Role } from '../../lib/api-types'
import {
  aCategory,
  aDocument,
  aModel,
  aPage,
  aSession,
  CATEGORIES,
  failure,
  fakeApi,
  noContent,
  ok,
  unreachable,
} from '../../test/fake-api'
import { renderApp } from '../../test/render-app'

const PAGE = '/documentos/documento-1'
const GET = 'GET /documents/documento-1'
const CHANGE = 'PATCH /documents/documento-1'
const SHARE = 'PUT /documents/documento-1/sharing'
const UNSHARE = 'DELETE /documents/documento-1/sharing'

const { account } = aSession()
const as = (role: Role) => ok(aSession({ account: { ...account, role } }))

/** Abre la ficha de un documento así, con una cuenta que tiene ese papel en el taller. */
async function openSheet(changes: Partial<DocumentResponse> = {}, role: Role = 'owner') {
  const api = fakeApi({
    'GET /sessions/current': as(role),
    [CATEGORIES]: aPage([aCategory()]),
    'GET /vehicle-models/modelo-1': ok(aModel()),
    [GET]: ok(aDocument(changes)),
  })
  const app = renderApp(PAGE)
  await screen.findByRole('heading', { name: 'Manual de taller' })
  return { api, ...app }
}

type Sheet = Awaited<ReturnType<typeof openSheet>>

const button = (name: string | RegExp) => screen.getByRole('button', { name })
const dialog = () => screen.getByRole('dialog')
const audience = () => screen.getByText('Quién lo ve').nextElementSibling?.textContent
const routes = ({ api }: Sheet) => api.sent.map(({ route }) => route)

async function choose({ user }: Sheet, name: string) {
  await user.click(button('Más opciones'))
  await user.click(button(name))
}

test('AC-024: antes de compartirlo se ve qué verán los demás', async () => {
  const sheet = await openSheet({ description: '<b>Motor</b> 1.9', model_ids: ['modelo-1'] })
  await choose(sheet, 'Compartir')
  await within(dialog()).findByText('Motor')
  const shown = [...dialog().querySelectorAll('dl > div')].map((row) => row.textContent)
  expect(shown).toEqual([
    'TítuloManual de taller',
    'TipoManual',
    'CategoríaMotor',
    expect.stringMatching(/^ModelosSEAT Ibiza/),
    'Descripción<b>Motor</b> 1.9',
  ])
  expect(dialog().textContent).toContain('Comprueba que no lleva matrículas ni datos de clientes.')
  expect(dialog().textContent).toContain('como el nombre de su autor, también los verán')
  expect(routes(sheet)).not.toContain(SHARE)
})

test('AC-024: también verán para qué coches sirve: todos y sus marcas', async () => {
  const sheet = await openSheet({ is_general: true, brands: ['Citroën', 'Suzuki'] })
  await choose(sheet, 'Compartir')
  await within(dialog()).findByText('Todos')
  const shown = [...dialog().querySelectorAll('dl > div')].map((row) => row.textContent)
  expect(shown).toContain('Para qué cochesTodos')
  expect(shown).toContain('MarcasCitroën, Suzuki')
})

test('AC-024: de una foto dice que va sin el lugar donde se hizo', async () => {
  const file = { format: 'jpg', size_bytes: 1000, original_name: 'foto.jpg' } as const
  await choose(await openSheet({ file }), 'Compartir')
  await within(dialog()).findByText(/sin el lugar donde se hizo/)
  expect(dialog().textContent).not.toContain('autor')
})

test('AC-024: compartirlo y dejar de compartirlo se nota en la ficha', async () => {
  const sheet = await openSheet()
  const { api, user } = sheet
  api.reply(SHARE, noContent())
  api.reply(UNSHARE, noContent())
  await choose(sheet, 'Compartir')
  await user.click(await within(dialog()).findByRole('button', { name: 'Compartir' }))
  const shared = await screen.findByText('Ahora lo ven todos los talleres.')
  expect(document.activeElement).toBe(shared.parentElement)
  expect(audience()).toBe('Todos los talleres')
  expect(screen.queryByRole('dialog')).toBeNull()

  await choose(sheet, 'Dejar de compartir')
  expect(dialog().textContent).toContain('Lo que ya hayan descargado no se puede retirar.')
  await user.click(within(dialog()).getByRole('button', { name: 'Dejar de compartir' }))
  const unshared = await screen.findByText('Ya solo lo ve tu taller.')
  expect(document.activeElement).toBe(unshared.parentElement)
  expect(audience()).toBe('Solo tu taller')
})

test('AC-024: sin confirmarlo no se comparte ni se deja de compartir', async () => {
  const sheet = await openSheet()
  await choose(sheet, 'Compartir')
  await sheet.user.click(await screen.findByRole('button', { name: 'Cancelar' }))
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(routes(sheet)).not.toContain(SHARE)
})

test('si no llega lo que verán los demás, no deja compartirlo a ciegas', async () => {
  const sheet = await openSheet()
  sheet.api.reply(CATEGORIES, unreachable)
  await choose(sheet, 'Compartir')
  await within(dialog()).findByRole('alert')
  expect(within(dialog()).queryByRole('button', { name: 'Compartir' })).toBeNull()
  sheet.api.reply(CATEGORIES, aPage([aCategory()]))
  await sheet.user.click(button('Volver a intentarlo'))
  expect(await within(dialog()).findByRole('button', { name: 'Compartir' })).toBeTruthy()
})

test('AC-125: si otro taller ya lo comparte, lo dice y ofrece verlo', async () => {
  const sheet = await openSheet()
  const message = 'Ese documento ya está compartido'
  sheet.api.reply(SHARE, failure(409, 'conflict', message, { existing_id: 'el-otro' }))
  sheet.api.reply('GET /documents/el-otro', ok(aDocument({ id: 'el-otro', title: 'El otro' })))
  sheet.api.reply('GET /documents/el-otro/annotations?limit=100&offset=0', aPage([]))
  await choose(sheet, 'Compartir')
  await sheet.user.click(await within(dialog()).findByRole('button', { name: 'Compartir' }))
  expect((await screen.findByRole('alert')).textContent).toContain(message)
  await sheet.user.click(screen.getByRole('link', { name: 'Ver el que ya está' }))
  expect(await screen.findByRole('heading', { name: 'El otro' })).toBeTruthy()
  expect(screen.queryByRole('dialog')).toBeNull()
})

test('WEB-R001: compartir solo se le ofrece al responsable', async () => {
  const { user } = await openSheet({}, 'user')
  await user.click(button('Más opciones'))
  const options = within(dialog()).getAllByRole('button')
  expect(options.map((one) => one.textContent)).toEqual(['', 'Enviar a la papelera'])
})

test('WEB-R001: con uno que comparte otro taller no se ofrece nada de esto', async () => {
  await openSheet({ is_own: false, is_shared: true }, 'admin')
  expect(screen.getByRole('link', { name: 'Corregir datos' })).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'Más opciones' })).toBeNull()
})

test('AC-124: al responsable se le ofrece dejar de compartirlo y enviarlo', async () => {
  const sheet = await openSheet({ is_shared: true })
  const { api, user } = sheet
  await choose(sheet, 'Enviar a la papelera')
  expect(within(dialog()).getByRole('heading').textContent).toBe(
    'Antes hay que dejar de compartirlo',
  )
  expect(routes(sheet)).not.toContain(CHANGE)

  api.reply(UNSHARE, noContent())
  api.reply(CHANGE, unreachable)
  await user.click(button('Dejar de compartir y enviar a la papelera'))
  await within(dialog()).findByRole('alert')
  // Se ha quedado a medias, y la ficha lo cuenta como está.
  expect(audience()).toBe('Solo tu taller')

  api.reply(CHANGE, ok(aDocument({ is_trashed: true })))
  await user.click(button('Dejar de compartir y enviar a la papelera'))
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  const notice = screen.getByText(/^Enviado a la papelera/)
  expect(document.activeElement).toBe(notice.parentElement)
  expect(api.sent.at(-1)).toEqual({ route: CHANGE, body: { is_trashed: true } })
})

test('AC-124: a los demás se les dice a quién pedirlo', async () => {
  const sheet = await openSheet({ is_shared: true }, 'user')
  await choose(sheet, 'Enviar a la papelera')
  expect(dialog().textContent).toContain('Pide a quien es responsable de tu taller')
  await sheet.user.click(button('Entendido'))
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(routes(sheet).filter((route) => !route.startsWith('GET'))).toEqual([])
})
