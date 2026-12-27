import { act, fireEvent, screen, waitFor, within } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'

import type { DocumentResponse } from '../../lib/api-types'
import {
  aCategory,
  aDocument,
  aModel,
  aPage,
  aPreparation,
  aSession,
  aVehicle,
  CATEGORIES,
  failure,
  fakeApi,
  ok,
  unreachable,
} from '../../test/fake-api'
import { renderApp } from '../../test/render-app'

const PAGE = '/documentos/documento-1'
const GET = 'GET /documents/documento-1'
const RETRY = 'POST /documents/documento-1/retries'
const CHANGE = 'PATCH /documents/documento-1'
const BASE = {
  'GET /sessions/current': ok(aSession()),
  [CATEGORIES]: aPage([aCategory()]),
  'GET /vehicles/coche-1': ok(aVehicle()),
  'GET /vehicle-models/modelo-1': ok(aModel()),
}
const PENDING = aPreparation({ state: 'pending', has_text: false })

/** Abre la ficha de un documento así. */
function openSheet(changes: Partial<DocumentResponse> = {}, more = {}) {
  const api = fakeApi({ ...BASE, [GET]: ok(aDocument(changes)), ...more })
  return { api, ...renderApp(PAGE) }
}

const link = (name: string | RegExp) => screen.findByRole<HTMLAnchorElement>('link', { name })
const datum = (name: string) => screen.getByText(name).nextElementSibling?.textContent

afterEach(() => void vi.useRealTimers())

test('la ficha dice qué es, para qué sirve, cuánto ocupa y quién lo ve', async () => {
  openSheet({
    title: 'Frenos del Ibiza',
    description: '<b>Página 12</b>\nPar de apriete',
    vehicle_ids: ['coche-1'],
    model_ids: ['modelo-1'],
    file: { format: 'pdf', size_bytes: 17.5 * 1024 * 1024, original_name: 'x.pdf' },
  })
  expect(await screen.findByRole('heading', { name: 'Frenos del Ibiza' })).toBeTruthy()
  expect(await screen.findByText('Manual, en Motor')).toBeTruthy()
  // AC-304: lo escrito es siempre texto.
  expect(screen.getByText(/<b>Página 12<\/b>/)).toBeTruthy()
  expect((await link(/^Ibiza rojo/)).getAttribute('href')).toBe('/coches/coche-1')
  expect(await screen.findByText(/^SEAT Ibiza, /, { selector: 'p' })).toBeTruthy()
  expect(datum('Fichero')).toBe('PDF, 17,5 MB')
  expect(datum('Subido')).toBe('22 de diciembre de 2026')
  expect(datum('Quién lo ve')).toBe('Solo tu taller')
  // El título lo puede leer quien mire la pestaña o el historial.
  expect(document.title).not.toContain('Frenos')
})

test('AC-016: se abre en el visor y se descarga el original', async () => {
  openSheet({ is_general: true })
  const open = await link('Abrir')
  expect(open.getAttribute('href')).toBe('/documentos/documento-1/ver')
  expect(open.target).toBe('')
  const download = await link('Descargar')
  expect(download.getAttribute('href')).toBe('/api/v1/documents/documento-1/file?download=true')
  expect(await screen.findByText('Todos los coches: es un documento general.')).toBeTruthy()
})

test('AC-016: un TXT se abre en otra pestaña', async () => {
  openSheet({ file: { format: 'txt', size_bytes: 1000, original_name: 'x.txt' } })
  const open = await link('Abrir')
  expect(open.getAttribute('href')).toBe('/api/v1/documents/documento-1/file')
  expect(open.target).toBe('_blank')
  expect(open.rel).toContain('noopener')
})

test('AC-016: un Word sin versión en PDF solo se puede descargar', async () => {
  const file = { format: 'docx' as const, size_bytes: 1000, original_name: 'x.docx' }
  openSheet({ file, preparation: PENDING })
  expect(await link('Descargar')).toBeTruthy()
  expect(screen.queryByRole('link', { name: /^Abrir/ })).toBeNull()
  expect(screen.getByText(/^Preparándolo\. Ya puedes descargarlo/)).toBeTruthy()
})

test('AC-107: el de otro taller no se corrige ni se reintenta, pero se vincula', async () => {
  openSheet({
    is_own: false,
    is_shared: true,
    preparation: aPreparation({ state: 'failed', reason: 'storage_full', has_text: false }),
  })
  const choose = await link('Elegir mis coches')
  expect(choose.getAttribute('href')).toBe('/documentos/documento-1/editar')
  expect(await link('Descargar')).toBeTruthy()
  expect(await link('Abrir')).toBeTruthy()
  expect(datum('Quién lo ve')).toBe('Todos los talleres. Lo comparte otro')
  expect(screen.getByRole('status').textContent).toBe('No queda espacio para prepararlo.')
  expect(screen.queryByRole('link', { name: 'Corregir datos' })).toBeNull()
  expect(screen.queryByRole('button', { name: 'Volver a intentarlo' })).toBeNull()
})

test('DOC-R011: el administrador también corrige lo compartido', async () => {
  const admin = aSession({ account: { id: 'a', username: 'admin', role: 'admin' } })
  const session = { 'GET /sessions/current': ok(admin) }
  openSheet({ is_own: false, is_shared: true }, session)
  expect(await link('Corregir datos')).toBeTruthy()
  expect(screen.queryByRole('link', { name: 'Elegir mis coches' })).toBeNull()
})

test('AC-108: al reintentar vuelve a la cola', async () => {
  const failed = aPreparation({ state: 'failed', reason: 'unexpected_error', has_text: false })
  const { api, user } = openSheet({ preparation: failed })
  api.reply(RETRY, unreachable)
  await user.click(await screen.findByRole('button', { name: 'Volver a intentarlo' }))
  expect((await screen.findByRole('alert')).textContent).toContain('No hay conexión')
  api.reply(RETRY, ok(aDocument({ preparation: PENDING })))
  await user.click(screen.getByRole('button', { name: 'Volver a intentarlo' }))
  expect(await screen.findByText(/^Preparándolo/)).toBeTruthy()
  expect(screen.queryByRole('alert')).toBeNull()
})

test('AC-108: si al reintentar vuelve igual, lo dice y deja de ofrecerlo', async () => {
  const partial = aDocument({ preparation: aPreparation({ is_partial: true }) })
  const { user } = openSheet(partial, { [RETRY]: ok(partial) })
  await user.click(await screen.findByRole('button', { name: 'Volver a intentarlo' }))
  expect(await screen.findByText('No se puede leer nada más de este documento.')).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'Volver a intentarlo' })).toBeNull()
})

test('AC-118: uno de la papelera lo dice, y se recupera ahí mismo', async () => {
  const { api, user } = openSheet({ is_trashed: true }, { [CHANGE]: ok(aDocument()) })
  expect(await screen.findByText('Este documento está en la papelera.')).toBeTruthy()
  await user.click(screen.getByRole('button', { name: 'Recuperar' }))
  await waitFor(() => expect(screen.queryByText(/papelera/)).toBeNull())
  expect(api.sent).toContainEqual({ route: CHANGE, body: { is_trashed: false } })
})

test('AC-208: si no existe o es de otro taller, lo dice y ofrece ir al inicio', async () => {
  fakeApi({ ...BASE, [GET]: failure(404, 'not_found', 'No se ha encontrado') })
  renderApp(PAGE)
  expect((await screen.findByRole('alert')).textContent).toContain('No se ha encontrado')
  expect(screen.getByRole('link', { name: /inicio/i })).toBeTruthy()
})

test('si sus coches no llegan, el documento se puede abrir igual', async () => {
  const { api, user } = openSheet(
    { vehicle_ids: ['coche-1'] },
    { 'GET /vehicles/coche-1': unreachable },
  )
  const alert = await screen.findByRole('alert')
  expect(await link('Descargar')).toBeTruthy()
  api.reply('GET /vehicles/coche-1', failure(404, 'not_found'))
  await user.click(within(alert).getByRole('button', { name: 'Volver a intentarlo' }))
  // Se ha eliminado entre medias: ya no sirve para ningún coche (DOC-R002).
  expect(await screen.findByText(/^No se ha elegido para qué coches sirve/)).toBeTruthy()
})

/** Adelanta el reloj, y con él lo que se está esperando. */
const wait = (seconds: number) => act(() => vi.advanceTimersByTimeAsync(seconds * 1000))

function showPage(isSeen: boolean) {
  vi.spyOn(document, 'visibilityState', 'get').mockReturnValue(isSeen ? 'visible' : 'hidden')
  fireEvent(document, new Event('visibilitychange'))
}

test('AC-015: se actualiza sola hasta que termina, y solo mientras se ve', async () => {
  vi.useFakeTimers()
  const { api } = openSheet({ preparation: PENDING, vehicle_ids: ['coche-1'] })
  const asked = () => api.sent.filter(({ route }) => route === GET).length
  await wait(0)
  expect(screen.getByText(/^Preparándolo/)).toBeTruthy()
  expect(asked()).toBe(1)
  await wait(5)
  expect(asked()).toBe(2)
  // Si una vez falla, no lo cuenta y sigue preguntando.
  api.reply(GET, unreachable)
  await wait(5)
  expect(screen.queryByRole('alert')).toBeNull()
  await wait(5)
  expect(asked()).toBe(4)

  showPage(false)
  await wait(120)
  expect(asked()).toBe(4)
  // Al volver no espera. Y ya ha pasado el primer minuto: después, de vez en cuando.
  api.reply(GET, ok(aDocument({ preparation: PENDING, vehicle_ids: ['coche-1'] })))
  showPage(true)
  await wait(0)
  expect(asked()).toBe(5)
  await wait(29)
  expect(asked()).toBe(5)
  api.reply(GET, ok(aDocument({ vehicle_ids: ['coche-1'] })))
  await wait(1)
  expect(screen.queryByText(/^Preparándolo/)).toBeNull()
  await wait(120)
  expect(asked()).toBe(6)
  // Sus coches no se han vuelto a pedir con cada pregunta.
  expect(api.sent.filter(({ route }) => route === 'GET /vehicles/coche-1')).toHaveLength(1)
})
