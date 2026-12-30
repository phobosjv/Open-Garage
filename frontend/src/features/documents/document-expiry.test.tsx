import { act, screen, waitFor, within } from '@testing-library/react'
import { expect, test } from 'vitest'

import type { DocumentResponse, ExpiringDocumentResponse, ExpiryNotice } from '../../lib/api-types'
import {
  aCategory,
  aDocument,
  aPage,
  aSession,
  aVehicle,
  CATEGORIES,
  failure,
  fakeApi,
  ok,
  SHEET_EXPIRING,
} from '../../test/fake-api'
import { renderApp } from '../../test/render-app'

const CAR = '/coches/coche-1'
const SHEET = '/documentos/documento-1'
const GET = 'GET /documents/documento-1'
const NOTICE = 'GET /documents/documento-1/expiry-notice'
const MORE = 'GET /expiring-documents?vehicle_id=coche-1&limit=5&offset=5'
const BASE = {
  'GET /sessions/current': ok(aSession()),
  'GET /vehicles/coche-1': ok(aVehicle()),
  [CATEGORIES]: aPage([aCategory()]),
}
const OLD_ITV = aDocument({
  title: 'ITV de 2025',
  kind: 'photo',
  vehicle_ids: ['coche-1'],
  expires_on: '2026-12-01',
})
const IBIZA = { id: 'coche-1', alias: 'Ibiza rojo' }

type Api = ReturnType<typeof fakeApi>

function aWarning(
  document: Partial<DocumentResponse>,
  notice: ExpiryNotice = 'expired',
  vehicles = [IBIZA],
): ExpiringDocumentResponse {
  return { document: aDocument(document), notice, vehicles }
}

const block = () => screen.getByRole('heading', { name: 'Caduca pronto' }).closest('section')!
const datum = (name: string) =>
  screen.queryByText(name, { selector: 'dt' })?.nextElementSibling?.textContent

/** Espera a que haya llegado lo que se pidió: lo que no ha salido ya no va a salir. */
async function answered(api: Api, route: string) {
  await waitFor(() => expect(api.sent.map((sent) => sent.route)).toContain(route))
  await act(() => new Promise((resolve) => setTimeout(resolve, 50)))
}

test('AC-035: el coche avisa de su ITV caducada, encima de sus documentos, y lleva a ella', async () => {
  fakeApi({
    ...BASE,
    [SHEET_EXPIRING]: aPage([aWarning(OLD_ITV)]),
    [GET]: ok(OLD_ITV),
    [NOTICE]: ok({ notice: 'expired' }),
  })
  const { user, path } = renderApp(CAR)
  await screen.findByRole('heading', { name: 'Caduca pronto' })
  const warning = within(block()).getByRole('listitem')
  expect(warning.textContent).toBe('ITV de 2025Ibiza rojoCaducó el 1 de diciembre de 2026')
  const documents = await screen.findByText('Aún no hay ningún documento para este coche.')
  expect(block().compareDocumentPosition(documents)).toBe(Node.DOCUMENT_POSITION_FOLLOWING)

  await user.click(within(warning).getByRole('link', { name: /^ITV de 2025/ }))
  expect(path()).toBe(SHEET)
  expect(await screen.findByText('Caducó el 1 de diciembre de 2026')).toBeTruthy()
  expect(datum('Caduca')).toBe('1 de diciembre de 2026')
})

test('AC-035: con otra ITV que caduca más tarde, ni el coche ni la vieja avisan', async () => {
  const api = fakeApi({ ...BASE, [GET]: ok(OLD_ITV), [NOTICE]: ok({ notice: null }) })
  const { router } = renderApp(CAR)
  await answered(api, SHEET_EXPIRING)
  expect(screen.queryByText('Caduca pronto')).toBeNull()

  await act(() => router.navigate(SHEET))
  await answered(api, NOTICE)
  expect(screen.queryByText(/^Caducó el/)).toBeNull()
  // La vieja sigue enseñando su fecha.
  expect(datum('Caduca')).toBe('1 de diciembre de 2026')
})

test.each([
  ['AC-131: lo que comparte otro taller', { is_own: false, is_shared: true }],
  ['lo que está en la papelera', { is_trashed: true }],
])('%s enseña su fecha, pero no avisa ni lo pregunta', async (_, changes) => {
  const api = fakeApi({ ...BASE, [GET]: ok({ ...OLD_ITV, ...changes }) })
  renderApp(SHEET)
  await screen.findByRole('heading', { name: 'ITV de 2025' })
  expect(datum('Caduca')).toBe('1 de diciembre de 2026')
  expect(api.sent.map(({ route }) => route)).not.toContain(NOTICE)
})

test('lo que caduca pronto lo dice, y si hay más de 5, «Ver más» los trae', async () => {
  const soon = (day: number) =>
    aWarning({ id: `itv-${day}`, title: `ITV ${day}`, expires_on: `2027-01-0${day}` }, 'soon')
  const fiveFirst = [1, 2, 3, 4, 5].map(soon)
  fakeApi({ ...BASE, [SHEET_EXPIRING]: aPage(fiveFirst, 6), [MORE]: aPage([soon(6)], 6) })
  const { user } = renderApp(CAR)
  await screen.findByRole('heading', { name: 'Caduca pronto' })
  expect(within(block()).getAllByRole('listitem')).toHaveLength(5)
  expect(within(block()).getByText('Caduca el 1 de enero de 2027')).toBeTruthy()

  await user.click(within(block()).getByRole('button', { name: 'Ver más' }))
  expect(await within(block()).findByText('Caduca el 6 de enero de 2027')).toBeTruthy()
  expect(within(block()).queryByRole('button', { name: 'Ver más' })).toBeNull()
})

test('si no se puede saber qué caduca, lo dice, y se puede volver a intentar', async () => {
  const api = fakeApi({ ...BASE, [SHEET_EXPIRING]: failure(500, 'internal_error') })
  const { user } = renderApp(CAR)
  await screen.findByRole('heading', { name: 'Caduca pronto' })
  api.reply(SHEET_EXPIRING, aPage([aWarning(OLD_ITV)]))
  await user.click(within(block()).getByRole('button', { name: 'Volver a intentarlo' }))
  expect(await within(block()).findByText('Caducó el 1 de diciembre de 2026')).toBeTruthy()
})
