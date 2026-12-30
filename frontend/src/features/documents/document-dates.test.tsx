import { screen, waitFor, within } from '@testing-library/react'
import { expect, onTestFinished, test } from 'vitest'

import type { DocumentResponse } from '../../lib/api-types'
import {
  aCategory,
  aDocument,
  aFile,
  aFound,
  aPage,
  aSession,
  aVehicle,
  CATEGORIES,
  fakeApi,
  ok,
  SHEET_DOCUMENTS,
  UPLOAD,
} from '../../test/fake-api'
import { renderApp } from '../../test/render-app'

const SHEET = '/documentos/documento-1'
const GET = 'GET /documents/documento-1'
const CHANGE = 'PATCH /documents/documento-1'
const ITV = aDocument({
  title: 'ITV',
  kind: 'photo',
  is_general: true,
  issued_on: '2026-03-03',
  expires_on: '2027-03-03',
})
const BASE = {
  'GET /sessions/current': ok(aSession()),
  'GET /document-settings': ok({ max_upload_mb: 1 }),
  [CATEGORIES]: aPage([aCategory()]),
}
const TOO_EARLY = 'Caduca antes de la fecha del documento. Revisa las dos'

type User = ReturnType<typeof renderApp>['user']

const field = (name: string) => screen.getByLabelText<HTMLInputElement>(name)
const button = (name: string) => screen.getByRole('button', { name })
const datum = (name: string) =>
  screen.queryByText(name, { selector: 'dt' })?.nextElementSibling?.textContent
const changesSent = (api: ReturnType<typeof fakeApi>) =>
  api.sent.filter(({ route }) => route === CHANGE).map(({ body }) => body)

async function fillDates(user: User, issued: string, expires: string) {
  await user.type(field('Fecha del documento'), issued)
  await user.type(field('Caduca el'), expires)
}

/** Una foto de la ITV, para todos los coches, con lo demás ya elegido. */
async function openUpload() {
  const api = fakeApi({ ...BASE, [GET]: ok(ITV), [UPLOAD]: ok(ITV, 201) })
  const app = renderApp('/documentos/subir')
  await app.user.upload(await screen.findByLabelText('Elegir un fichero'), aFile('itv.jpg'))
  await app.user.selectOptions(field('Qué es'), 'Foto')
  await app.user.selectOptions(field('De qué trata'), 'Motor')
  await app.user.click(screen.getByRole('checkbox', { name: 'Todos los coches' }))
  return { api, ...app }
}

async function openEdit(document: DocumentResponse) {
  const api = fakeApi({ ...BASE, [GET]: ok(document), [CHANGE]: ok(document) })
  const app = renderApp(`${SHEET}/editar`)
  await screen.findByRole('button', { name: 'Guardar' })
  return { api, ...app }
}

test('AC-033: se sube con sus dos fechas, y su ficha las dice', async () => {
  const { api, user, path } = await openUpload()
  expect(screen.getByText(/^Cuándo vence, o cuándo toca la siguiente/)).toBeTruthy()
  await fillDates(user, '2026-03-03', '2027-03-03')
  await user.click(button('Subir documento'))
  await waitFor(() => expect(path()).toBe(SHEET))

  const form = api.sent.find(({ route }) => route === UPLOAD)?.body as FormData
  expect([form.get('issued_on'), form.get('expires_on')]).toEqual(['2026-03-03', '2027-03-03'])
  await screen.findByRole('heading', { name: 'ITV' })
  expect(datum('Fecha')).toBe('3 de marzo de 2026')
  expect(datum('Caduca')).toBe('3 de marzo de 2027')
})

test('AC-033: al corregirlo se quita la de caducidad, y la otra sigue', async () => {
  const { api, user, path } = await openEdit(ITV)
  expect(field('Fecha del documento').value).toBe('2026-03-03')
  expect(field('Caduca el').value).toBe('2027-03-03')
  await user.clear(field('Caduca el'))
  api.reply(GET, ok({ ...ITV, expires_on: null }))
  await user.click(button('Guardar'))
  await waitFor(() => expect(path()).toBe(SHEET))

  expect(changesSent(api)).toEqual([{ expires_on: null }])
  await screen.findByRole('heading', { name: 'ITV' })
  expect(datum('Fecha')).toBe('3 de marzo de 2026')
  expect(datum('Caduca')).toBeUndefined()
})

test('al corregir uno sin fechas, se envían las que se ponen', async () => {
  const { api, user, path } = await openEdit(aDocument({ is_general: true }))
  await fillDates(user, '2026-03-03', '2026-03-03')
  await user.click(button('Guardar'))
  await waitFor(() => expect(path()).toBe(SHEET))
  expect(changesSent(api)).toEqual([{ issued_on: '2026-03-03', expires_on: '2026-03-03' }])
})

test('AC-129: si caduca antes que su fecha, no se sube y se dice junto a «Caduca el»', async () => {
  const { api, user } = await openUpload()
  await fillDates(user, '2027-03-03', '2026-03-03')
  await user.click(button('Subir documento'))
  expect(await screen.findByText(TOO_EARLY)).toBeTruthy()
  expect(field('Caduca el').getAttribute('aria-invalid')).toBe('true')
  expect(api.sent.some(({ route }) => route === UPLOAD)).toBe(false)
})

test('AC-129: al corregirlo tampoco se envía', async () => {
  const { api, user, path } = await openEdit(ITV)
  await user.clear(field('Fecha del documento'))
  await user.type(field('Fecha del documento'), '2027-03-04')
  await user.click(button('Guardar'))
  expect(await screen.findByText(TOO_EARLY)).toBeTruthy()
  expect(field('Caduca el').getAttribute('aria-invalid')).toBe('true')
  expect(changesSent(api)).toEqual([])
  expect(path()).toBe(`${SHEET}/editar`)
})

test('AC-130: con la hora de Nueva York, el día no se mueve', async () => {
  const zone = process.env.TZ
  process.env.TZ = 'America/New_York'
  onTestFinished(() => void (process.env.TZ = zone))
  // Si la zona no se hubiera cambiado, la prueba no probaría nada.
  expect(new Date('2027-03-03T00:00:00Z').getDate()).toBe(2)

  fakeApi({ ...BASE, [GET]: ok(ITV) })
  renderApp(SHEET)
  await screen.findByRole('heading', { name: 'ITV' })
  expect(datum('Caduca')).toBe('3 de marzo de 2027')
})

test('AC-131: lo que comparte otro taller enseña sus fechas', async () => {
  fakeApi({ ...BASE, [GET]: ok({ ...ITV, is_own: false, is_shared: true }) })
  renderApp(SHEET)
  await screen.findByRole('heading', { name: 'ITV' })
  expect(datum('Fecha')).toBe('3 de marzo de 2026')
  expect(datum('Caduca')).toBe('3 de marzo de 2027')
})

test('AC-131: al compartir uno con fechas, la pregunta dice que también se verán', async () => {
  const { account } = aSession()
  const owner = ok(aSession({ account: { ...account, role: 'owner' } }))
  fakeApi({ ...BASE, 'GET /sessions/current': owner, [GET]: ok(ITV) })
  const { user } = renderApp(SHEET)
  await user.click(await screen.findByRole('button', { name: 'Más opciones' }))
  await user.click(button('Compartir'))
  const dialog = screen.getByRole('dialog')
  await within(dialog).findByText('Fecha')
  const shown = [...dialog.querySelectorAll('dl > div')].map((row) => row.textContent)
  expect(shown).toContain('Fecha3 de marzo de 2026')
  expect(shown).toContain('Caduca3 de marzo de 2027')
})

test('AC-036: en la ficha de un coche, cada documento con fecha la enseña', async () => {
  const found = [
    aFound({ id: 'nueva', title: 'Factura nueva', kind: 'invoice', issued_on: '2026-11-02' }),
    aFound({ id: 'vieja', title: 'Factura vieja', kind: 'invoice', issued_on: '2025-01-15' }),
    aFound({ id: 'sin-fecha', title: 'Sin fecha', kind: 'invoice' }),
  ]
  fakeApi({ ...BASE, 'GET /vehicles/coche-1': ok(aVehicle()), [SHEET_DOCUMENTS]: aPage(found) })
  renderApp('/coches/coche-1')
  await screen.findByText('Factura nueva')
  const rows = screen.getAllByRole('link', { name: /^(Factura|Sin fecha)/ })
  expect(rows.map(({ textContent }) => textContent)).toEqual([
    expect.stringContaining('Factura, en Motor, del 2 de noviembre de 2026'),
    expect.stringContaining('Factura, en Motor, del 15 de enero de 2025'),
    expect.stringMatching(/Factura, en Motor$/),
  ])
})
