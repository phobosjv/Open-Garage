import { act, screen, waitFor, within } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'

import type { DocumentResponse, Role } from '../../lib/api-types'
import {
  aCategory,
  aDocument,
  aFound,
  aPage,
  aPreparation,
  aSession,
  CATEGORIES,
  failure,
  fakeApi,
  noContent,
  ok,
  unreachable,
} from '../../test/fake-api'
import { renderApp } from '../../test/render-app'

const SHEET = '/documentos/documento-1'
const GET = 'GET /documents/documento-1'
const CHANGE = 'PATCH /documents/documento-1'
const DELETE = 'DELETE /documents/documento-1'
const TRASH = 'GET /documents?trashed=true&limit=20&offset=0'

const { account } = aSession()
const trashed = (changes: Partial<DocumentResponse> = {}) =>
  aDocument({ is_trashed: true, ...changes })
const FRENOS = trashed({ id: 'documento-1', title: 'Frenos' })
const EMBRAGUE = trashed({ id: 'documento-2', title: 'Embrague', kind: 'diagram' })
const RUEDAS = trashed({ id: 'documento-3', title: 'Ruedas' })

function open(path: string, replies: Record<string, Response>, role: Role = 'owner') {
  const api = fakeApi({
    'GET /sessions/current': ok(aSession({ account: { ...account, role } })),
    [CATEGORIES]: aPage([aCategory()]),
    ...replies,
  })
  return { api, ...renderApp(path) }
}

const button = (name: string | RegExp) => screen.getByRole('button', { name })
const dialog = () => screen.getByRole('dialog')
const titles = () => screen.queryAllByRole('link').map((one) => one.firstChild?.textContent)
const row = (title: string) => {
  const found = screen.getAllByRole('listitem').find((one) => one.textContent?.includes(title))
  return within(found!)
}

afterEach(() => void vi.useRealTimers())

test('AC-025: enviarlo a la papelera no se pregunta, y se puede deshacer', async () => {
  const { api, user } = open(SHEET, { [GET]: ok(aDocument()), [CHANGE]: ok(trashed()) }, 'user')
  await user.click(await screen.findByRole('button', { name: 'Más opciones' }))
  await user.click(button('Enviar a la papelera'))
  const notice = await screen.findByText(/^Enviado a la papelera/)
  expect(document.activeElement).toBe(notice.parentElement)
  expect(api.sent.at(-1)).toEqual({ route: CHANGE, body: { is_trashed: true } })
  expect(screen.queryByRole('button', { name: 'Más opciones' })).toBeNull()

  api.reply(CHANGE, ok(aDocument()))
  await user.click(button('Deshacer'))
  const back = await screen.findByText('El documento vuelve a estar con los demás.')
  expect(document.activeElement).toBe(back.parentElement)
  expect(api.sent.at(-1)?.body).toEqual({ is_trashed: false })
  expect(button('Más opciones')).toBeTruthy()
})

test('si no se puede enviar, lo dice ahí mismo y se puede repetir', async () => {
  const { api, user } = open(SHEET, { [GET]: ok(aDocument()) })
  api.reply(CHANGE, unreachable)
  await user.click(await screen.findByRole('button', { name: 'Más opciones' }))
  await user.click(button('Enviar a la papelera'))
  expect((await within(dialog()).findByRole('alert')).textContent).toContain('No hay conexión')
  api.reply(CHANGE, ok(trashed()))
  await user.click(button('Enviar a la papelera'))
  await screen.findByText(/^Enviado a la papelera/)
  expect(screen.queryByRole('dialog')).toBeNull()
})

test('AC-025: al volver a la búsqueda ya no sale', async () => {
  const SEARCH = 'POST /document-searches?limit=20&offset=0'
  const { api, user, router } = open('/buscar', { [GET]: ok(aDocument()), [CHANGE]: ok(trashed()) })
  const none = aPage([])
  api.reply(SEARCH, aPage([aFound({})]))
  api.reply('POST /vehicle-searches?limit=3&offset=0', none)
  api.reply('POST /customer-searches?limit=3&offset=0', none)
  await user.type(await screen.findByRole('searchbox'), 'manual{Enter}')
  await user.click(await screen.findByRole('link', { name: /Manual de taller/ }))
  await user.click(await screen.findByRole('button', { name: 'Más opciones' }))
  await user.click(button('Enviar a la papelera'))
  await screen.findByText(/^Enviado a la papelera/)
  api.reply(SEARCH, none)
  await act(() => router.navigate(-1))
  await screen.findByRole('searchbox')
  await waitFor(() => expect(screen.queryByText('Cargando…')).toBeNull())
  expect(screen.queryByRole('link', { name: /Manual de taller/ })).toBeNull()
})

test('una respuesta atrasada no devuelve la ficha a como estaba', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true })
  const pending = aPreparation({ state: 'pending', has_text: false })
  const { api, user } = open(SHEET, {
    [GET]: ok(aDocument({ preparation: pending })),
    [CHANGE]: ok(trashed({ preparation: pending })),
  })
  await user.click(await screen.findByRole('button', { name: 'Más opciones' }))
  await user.click(button('Enviar a la papelera'))
  await screen.findByText(/^Enviado a la papelera/)
  expect(screen.getByText(/^Preparándolo/)).toBeTruthy()
  // Lo preguntó antes de enviarlo: aún dice que no está en la papelera.
  api.reply(GET, ok(aDocument()))
  await act(() => vi.advanceTimersByTimeAsync(6_000))
  expect(screen.queryByText(/^Preparándolo/)).toBeNull()
  // Solo sale en los que no están en la papelera.
  expect(screen.queryByRole('button', { name: 'Más opciones' })).toBeNull()
})

test('AC-026: desde su ficha se elimina para siempre, y se va a la papelera', async () => {
  const { api, user, path } = open(SHEET, { [GET]: ok(trashed()), [TRASH]: aPage([]) })
  await user.click(await screen.findByRole('button', { name: 'Eliminar para siempre' }))
  expect(dialog().textContent).toContain('sus anotaciones y sus vínculos')
  expect(dialog().textContent).toContain('otros talleres pueden haberlo usado')
  api.reply(DELETE, noContent())
  await user.click(within(dialog()).getByRole('button', { name: 'Eliminar para siempre' }))
  expect(await screen.findByText('No hay nada en la papelera.')).toBeTruthy()
  expect(path()).toBe('/papelera')
  expect(screen.queryByRole('dialog')).toBeNull()
})

test('la papelera enseña lo que hay, y dice que no se vacía sola', async () => {
  const { user, path } = open('/', { [TRASH]: aPage([FRENOS, EMBRAGUE]) })
  await user.click(await screen.findByRole('button', { name: 'Menú' }))
  await user.click(screen.getByRole('link', { name: 'Papelera' }))
  await screen.findByRole('link', { name: /Frenos/ })
  expect(path()).toBe('/papelera')
  expect(titles()).toEqual(['Frenos', 'Embrague'])
  expect(await row('Embrague').findByText('Esquema, en Motor')).toBeTruthy()
  expect(row('Embrague').getByText('Subido el 22 de diciembre de 2026')).toBeTruthy()
  expect(screen.getByText(/^No se vacía sola/)).toBeTruthy()
})

test('AC-025: desde la papelera se recupera, sin perder por dónde se iba', async () => {
  const { api, user } = open('/papelera', { [TRASH]: aPage([EMBRAGUE, FRENOS, RUEDAS]) }, 'user')
  await screen.findByRole('link', { name: /Frenos/ })
  api.reply(CHANGE, unreachable)
  await user.click(row('Frenos').getByRole('button', { name: 'Recuperar' }))
  expect(await row('Frenos').findByRole('alert')).toBeTruthy()

  api.reply(CHANGE, ok(aDocument()))
  await user.click(row('Frenos').getByRole('button', { name: 'Recuperar' }))
  const notice = await screen.findByText('«Frenos» vuelve a estar con los demás.')
  expect(document.activeElement).toBe(notice.parentElement)
  expect(titles()).toEqual(['Embrague', 'Ver el documento', 'Ruedas'])
  expect(screen.getByRole('link', { name: 'Ver el documento' }).getAttribute('href')).toBe(SHEET)
})

test('dos que se recuperan casi a la vez salen los dos de la lista', async () => {
  const { api, user } = open('/papelera', { [TRASH]: aPage([FRENOS, EMBRAGUE, RUEDAS]) })
  await screen.findByRole('link', { name: /Frenos/ })
  const answers: (() => void)[] = []
  const later = () => new Promise<Response>((done) => answers.push(() => done(ok(aDocument()))))
  api.reply(CHANGE, later)
  api.reply('PATCH /documents/documento-2', later)
  await user.click(row('Frenos').getByRole('button', { name: 'Recuperar' }))
  await user.click(row('Embrague').getByRole('button', { name: 'Recuperar' }))
  await act(async () => answers.forEach((answer) => answer()))
  await waitFor(() => expect(titles()).toEqual(['Ver el documento', 'Ruedas']))
})

test('AC-026: eliminar se pregunta, y si ya no estaba vale igual', async () => {
  const { api, user } = open('/papelera', { [TRASH]: aPage([FRENOS]) })
  await user.click(await screen.findByRole('button', { name: 'Eliminar para siempre' }))
  await user.click(within(dialog()).getByRole('button', { name: 'Dejarlo en la papelera' }))
  expect(titles()).toEqual(['Frenos'])

  api.reply(DELETE, failure(404, 'not_found'))
  await user.click(button('Eliminar para siempre'))
  await user.click(within(dialog()).getByRole('button', { name: 'Eliminar para siempre' }))
  const notice = await screen.findByText('«Frenos» se ha eliminado para siempre.')
  expect(document.activeElement).toBe(notice.parentElement)
  expect(screen.getByText('No hay nada en la papelera.')).toBeTruthy()
})

test('AC-026: si alguien lo ha recuperado antes, no se elimina y lo dice', async () => {
  const { api, user } = open('/papelera', { [TRASH]: aPage([FRENOS]) })
  await user.click(await screen.findByRole('button', { name: 'Eliminar para siempre' }))
  api.reply(DELETE, failure(409, 'conflict', 'No está en la papelera'))
  await user.click(within(dialog()).getByRole('button', { name: 'Eliminar para siempre' }))
  expect((await within(dialog()).findByRole('alert')).textContent).toBe('No está en la papelera')
  expect(titles()).toEqual(['Frenos'])
})

test('WEB-R001: eliminar para siempre solo se le ofrece al responsable', async () => {
  open('/papelera', { [TRASH]: aPage([FRENOS]) }, 'user')
  expect(await screen.findByRole('button', { name: 'Recuperar' })).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'Eliminar para siempre' })).toBeNull()
})

test('«Ver más» sigue por donde iba aunque se haya recuperado alguno', async () => {
  const { api, user } = open('/papelera', {
    [TRASH]: aPage([FRENOS, EMBRAGUE], 3),
    [CHANGE]: ok(aDocument()),
    'GET /documents?trashed=true&limit=20&offset=1': aPage([RUEDAS], 2),
  })
  await screen.findByRole('link', { name: /Frenos/ })
  await user.click(row('Frenos').getByRole('button', { name: 'Recuperar' }))
  await screen.findByText('«Frenos» vuelve a estar con los demás.')
  await user.click(button('Ver más'))
  const first = (await screen.findByRole('link', { name: /Ruedas/ })).closest('li')
  await waitFor(() => expect(document.activeElement).toBe(first))
  expect(titles()).toEqual(['Embrague', 'Ruedas'])
  expect(screen.queryByRole('button', { name: 'Ver más' })).toBeNull()
  expect(api.sent.filter(({ route }) => route.startsWith('GET /documents?'))).toHaveLength(2)
})
