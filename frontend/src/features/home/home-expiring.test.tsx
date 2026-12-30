import { act, screen, waitFor, within } from '@testing-library/react'
import { expect, test } from 'vitest'

import type { ExpiringDocumentResponse } from '../../lib/api-types'
import { aDocument, aPage, aSession, fakeApi, HOME_EXPIRING, ok } from '../../test/fake-api'
import { renderApp } from '../../test/render-app'

const SESSION = { 'GET /sessions/current': ok(aSession()) }
const INSURANCE = aDocument({ title: 'Seguro de la Kangoo', expires_on: '2026-12-20' })
const EXPIRED: ExpiringDocumentResponse = {
  document: INSURANCE,
  notice: 'expired',
  vehicles: [{ id: 'kangoo', alias: 'Kangoo blanca' }],
}
const SOON: ExpiringDocumentResponse = {
  document: aDocument({ id: 'itv', title: 'ITV del Ibiza', expires_on: '2027-01-09' }),
  notice: 'soon',
  vehicles: [
    { id: 'coche-1', alias: 'Ibiza rojo' },
    { id: 'vespa', alias: 'Vespa' },
  ],
}

const block = () => screen.getByRole('heading', { name: 'Caduca pronto' }).closest('section')!

test('AC-034: el inicio enseña lo caducado y lo que caduca pronto, con sus coches', async () => {
  fakeApi({
    ...SESSION,
    [HOME_EXPIRING]: aPage([EXPIRED, SOON]),
    'GET /documents/documento-1': ok(INSURANCE),
    'GET /documents/documento-1/expiry-notice': ok({ notice: 'expired' }),
  })
  const { user, path } = renderApp('/')
  await screen.findByRole('heading', { name: 'Caduca pronto' })
  const rows = within(block()).getAllByRole('listitem')
  expect(rows.map(({ textContent }) => textContent)).toEqual([
    'Seguro de la KangooKangoo blancaCaducó el 20 de diciembre de 2026',
    'ITV del IbizaIbiza rojo, VespaCaduca el 9 de enero de 2027',
  ])
  // Entre «Explorar por categorías» y «Tus coches».
  const explore = screen.getByRole('link', { name: 'Explorar por categorías' })
  const vehicles = screen.getByRole('heading', { name: 'Tus coches' })
  expect(explore.compareDocumentPosition(block())).toBe(Node.DOCUMENT_POSITION_FOLLOWING)
  expect(block().compareDocumentPosition(vehicles)).toBe(Node.DOCUMENT_POSITION_FOLLOWING)

  await user.click(within(rows[0]!).getByRole('link', { name: /^Seguro de la Kangoo/ }))
  expect(path()).toBe('/documentos/documento-1')
  expect(await screen.findByText('Caducó el 20 de diciembre de 2026')).toBeTruthy()
})

test('AC-034: si no hay nada que caduque, el bloque no sale', async () => {
  const api = fakeApi(SESSION)
  renderApp('/')
  await screen.findByRole('heading', { name: 'Tus coches' })
  await waitFor(() => expect(api.sent.map(({ route }) => route)).toContain(HOME_EXPIRING))
  // Lo que no ha salido cuando ya ha llegado la respuesta, ya no va a salir.
  await act(() => new Promise((resolve) => setTimeout(resolve, 50)))
  expect(screen.queryByText('Caduca pronto')).toBeNull()
})
