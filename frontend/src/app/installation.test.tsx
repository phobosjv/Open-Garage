import { act, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, test } from 'vitest'

import { AS_INSTALLED, installation, type Installation } from '../lib/installation'
import { invitationText } from '../lib/invitations'
import { aPage, aSession, failure, fakeApi, ok } from '../test/fake-api'
import { renderApp } from '../test/render-app'

const CURRENT = 'GET /sessions/current'
const RUIZ: Installation = {
  name: 'Talleres Ruiz',
  logoUrl: '/api/v1/installation/logo?v=9c1f0a7e',
  iconUrl: '/api/v1/installation/icon?v=9c1f0a7e',
}

/** El de Open Garage, que lleva la web (ADR-0027). */
const OPEN_GARAGE_LOGO = '/logo-open-garage.png'

/** Las imágenes que hay en esa parte. El logo no tiene nombre, así que no se busca por su papel. */
const imagesIn = (part: Element | null) => [...(part?.querySelectorAll('img') ?? [])]
const sourcesIn = (part: Element | null) => imagesIn(part).map((image) => image.getAttribute('src'))

afterEach(() => {
  installation.note(AS_INSTALLED)
  localStorage.clear()
})

test('AC-403: la entrada lleva el logo encima del nombre, y el nombre se lee una vez', async () => {
  installation.note(RUIZ)
  fakeApi({ [CURRENT]: failure(401, 'unauthenticated') })
  renderApp('/entrar')

  const heading = await screen.findByRole('heading', { level: 1 })

  expect(heading.textContent).toBe('Talleres Ruiz')
  const [logo] = imagesIn(heading)
  expect([logo?.getAttribute('src'), logo?.getAttribute('alt')]).toEqual([RUIZ.logoUrl, ''])
  expect(screen.queryAllByRole('img')).toEqual([])
  expect(document.title).toBe('Entrar - Talleres Ruiz')
})

test('AC-013: sin logo propio, la entrada lleva el de Open Garage', async () => {
  fakeApi({ [CURRENT]: failure(401, 'unauthenticated') })
  renderApp('/entrar')

  const heading = await screen.findByRole('heading', { level: 1 })

  expect(heading.textContent).toBe('Open Garage')
  expect(sourcesIn(document.body)).toEqual([OPEN_GARAGE_LOGO])
  expect(imagesIn(heading)[0]?.getAttribute('alt')).toBe('')
  expect(document.title).toBe('Entrar - Open Garage')
})

test('mientras averigua quién es, también los dice', async () => {
  installation.note(RUIZ)
  fakeApi({ [CURRENT]: () => new Promise<Response>(() => {}) })
  renderApp('/')

  await screen.findByRole('status')

  expect(screen.getByRole('main').textContent).toContain('Talleres Ruiz')
  expect(imagesIn(screen.getByRole('main')).map((logo) => logo.getAttribute('src'))).toEqual([
    RUIZ.logoUrl,
  ])
})

test('mientras se restaura una copia, también', async () => {
  installation.note(RUIZ)
  const restoring = { reason: 'restoring' }
  fakeApi({ [CURRENT]: failure(503, 'service_unavailable', 'Restaurando', restoring) })
  renderApp('/')

  await screen.findByRole('heading', { name: 'Se está restaurando una copia' })

  expect(screen.getByRole('main').textContent).toContain('Talleres Ruiz')
  expect(imagesIn(screen.getByRole('main'))).toHaveLength(1)
})

test('cada pantalla lleva el logo en la cabecera, y la pestaña el nombre', async () => {
  installation.note(RUIZ)
  fakeApi({
    [CURRENT]: ok(aSession()),
    'GET /vehicles?archived=false&limit=24&offset=0': aPage([]),
  })
  const { router } = renderApp('/')
  await screen.findByRole('heading', { name: 'Taller Sur' })

  expect(imagesIn(screen.getByRole('banner')).map((logo) => logo.getAttribute('src'))).toEqual([
    RUIZ.logoUrl,
  ])
  expect(document.title).toBe('Talleres Ruiz')

  await act(() => router.navigate('/coches'))
  await screen.findByRole('heading', { level: 1, name: 'Tus coches' })
  expect(imagesIn(screen.getByRole('banner'))).toHaveLength(1)
  expect(document.title).toBe('Tus coches - Talleres Ruiz')
})

test('si cambian, la pestaña y la cabecera cambian en el acto', async () => {
  installation.note(RUIZ)
  fakeApi({ [CURRENT]: ok(aSession()) })
  renderApp('/')
  await screen.findByRole('heading', { name: 'Taller Sur' })

  act(() => installation.note({ name: 'Motos Sol', logoUrl: null, iconUrl: null }))

  await waitFor(() => expect(document.title).toBe('Motos Sol'))
  expect(sourcesIn(screen.getByRole('banner'))).toEqual([OPEN_GARAGE_LOGO])
})

test('la invitación empieza por el nombre de la aplicación', () => {
  const invitation = {
    username: 'paco',
    temporaryPassword: 'k7mf',
    expiresAt: '2026-12-29T10:00:00Z',
  }

  expect(invitationText(invitation, null).split('\n')[0]).toBe('Open Garage')
  installation.note(RUIZ)
  expect(invitationText(invitation, null).split('\n')[0]).toBe('Talleres Ruiz')
})
