import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'

import { AS_INSTALLED, installation } from '../../lib/installation'
import { invitationText } from '../../lib/invitations'
import { UNREADABLE_LOGO } from '../../lib/logo-png'
import { aSession, anAdminSession, failure, fakeApi, noContent, ok } from '../../test/fake-api'
import { renderApp } from '../../test/render-app'

const PAGE = '/administracion/nombre-y-logo'
const CURRENT = 'GET /sessions/current'
const GET = 'GET /installation'
const PATCH = 'PATCH /installation'
const PUT = 'PUT /installation/logo'
const DELETE = 'DELETE /installation/logo'
const LOGO_URL = '/api/v1/installation/logo?v=9c1f0a7e'
const ICON_URL = '/api/v1/installation/icon?v=9c1f0a7e'
const PLAIN = { name: 'Open Garage', logo_url: null, icon_url: null }
const WITH_LOGO = { ...PLAIN, logo_url: LOGO_URL, icon_url: ICON_URL }
const TOO_HEAVY = 'El logo ocupa demasiado. Prueba con una imagen más sencilla'
/** Los de Open Garage, que lleva la web (ADR-0027). */
const OPEN_GARAGE_LOGO = '/logo-open-garage.png'
const OPEN_GARAGE_ICON = '/icons/icon-192.png'
const BACK = 'Volver al de Open Garage'

// jsdom no abre ni dibuja imágenes. Que salga lo que tiene que salir se comprueba con Playwright.
beforeEach(() => {
  vi.stubGlobal('createImageBitmap', ({ name }: File) => {
    const [width, height] = name.split(/[x.]/).map(Number)
    const close = () => undefined
    return width ? Promise.resolve({ width, height, close }) : Promise.reject(new Error('no'))
  })
  const brush = { drawImage: () => undefined } as unknown as CanvasRenderingContext2D
  vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(brush as never)
  vi.spyOn(HTMLCanvasElement.prototype, 'toBlob').mockImplementation(function (
    this: HTMLCanvasElement,
    done,
    type,
  ) {
    done(new Blob([`${this.width}x${this.height}`], { type }))
  })
})

afterEach(() => {
  installation.note(AS_INSTALLED)
  localStorage.clear()
})

function openPage(replies: Parameters<typeof fakeApi>[0] = {}) {
  const api = fakeApi({ [CURRENT]: ok(anAdminSession()), [GET]: ok(PLAIN), ...replies })
  return { api, ...renderApp(PAGE) }
}

/** El nombre dice lo que mide: `4000x3000.jpg`. */
const anImage = (name: string, type = 'image/jpeg') => new File(['x'], name, { type })
const routesSent = (api: ReturnType<typeof fakeApi>) => api.sent.map(({ route }) => route)
const imageIn = (part: HTMLElement) => part.querySelector('img')?.getAttribute('src')
/** Cómo queda al entrar y en la pestaña. */
const previews = () => screen.getAllByRole('figure').map(imageIn)

test('AC-010: el nombre se ve en el acto en la pestaña, y en la siguiente invitación', async () => {
  const { api, user } = openPage({ [PATCH]: ok({ ...PLAIN, name: 'Talleres Ruiz' }) })
  const field = await screen.findByLabelText<HTMLInputElement>('Nombre de la aplicación')
  expect(
    screen.getByText(/lo ve cualquiera que abra la dirección, también sin entrar/),
  ).toBeTruthy()
  expect(field.value).toBe('Open Garage')

  await user.clear(field)
  await user.type(field, 'Talleres Ruiz ')
  await user.click(screen.getByRole('button', { name: 'Guardar' }))

  await screen.findByText('Nombre guardado.')
  expect(api.sent.find(({ route }) => route === PATCH)?.body).toEqual({ name: 'Talleres Ruiz ' })
  expect(field.value).toBe('Talleres Ruiz')
  await waitFor(() => expect(document.title).toBe('Nombre y logo - Talleres Ruiz'))
  const invitation = { username: 'paco', temporaryPassword: 'k7mf', expiresAt: '2026-12-29T10:00Z' }
  expect(invitationText(invitation, null).split('\n')[0]).toBe('Talleres Ruiz')
})

test('un nombre que no vale se dice junto al campo', async () => {
  const message = 'Escribe un nombre de 1 a 40 caracteres, en una sola línea'
  const details = { fields: ['body.name'] }
  const { user } = openPage({ [PATCH]: failure(422, 'validation_error', message, details) })
  const field = await screen.findByLabelText<HTMLInputElement>('Nombre de la aplicación')

  await user.type(field, ' de verdad')
  await user.click(screen.getByRole('button', { name: 'Guardar' }))

  await screen.findByText(message)
  expect(field.getAttribute('aria-invalid')).toBe('true')
  expect(installation.read().name).toBe('Open Garage')
})

test('AC-011: una foto del móvil se envía en PNG de 512 × 384, y se ve en el acto', async () => {
  const { api, user } = openPage({ [PUT]: ok(WITH_LOGO) })
  expect(await screen.findByText(/Es el de Open Garage/)).toBeTruthy()

  await user.upload(screen.getByLabelText('Poner otro logo'), anImage('4000x3000.jpg'))

  await screen.findByText('Logo puesto.')
  const sent = api.sent.find(({ route }) => route === PUT)?.body as Blob
  expect([sent.type, await sent.text()]).toEqual(['image/png', '512x384'])
  expect(imageIn(screen.getByRole('banner'))).toBe(LOGO_URL)
  expect(previews()).toEqual([LOGO_URL, ICON_URL])
  expect(screen.getByLabelText('Cambiar logo')).toBeTruthy()
  expect(screen.getByRole('button', { name: BACK })).toBeTruthy()
})

test('AC-013: sin logo propio enseña el de Open Garage, y ofrece poner otro', async () => {
  openPage()

  expect(await screen.findByText(/Es el de Open Garage. Puedes poner otro/)).toBeTruthy()
  expect(previews()).toEqual([OPEN_GARAGE_LOGO, OPEN_GARAGE_ICON])
  expect(imageIn(screen.getByRole('banner'))).toBe(OPEN_GARAGE_LOGO)
  expect(screen.getByLabelText('Poner otro logo')).toBeTruthy()
  expect(screen.queryByRole('button', { name: BACK })).toBeNull()
})

test('AC-205: lo que no es una imagen, o un SVG, se dice y no se envía', async () => {
  const { api } = openPage()
  const input = await screen.findByLabelText('Poner otro logo')

  fireEvent.change(input, { target: { files: [anImage('logo.svg', 'image/svg+xml')] } })
  expect(await screen.findByText(UNREADABLE_LOGO)).toBeTruthy()
  fireEvent.change(input, { target: { files: [anImage('notas.txt', 'text/plain')] } })
  await waitFor(() => expect(screen.queryByRole('status')).toBeNull())

  expect(screen.getByText(UNREADABLE_LOGO)).toBeTruthy()
  expect(routesSent(api)).not.toContain(PUT)
})

test('AC-206: si ocupa demasiado lo dice, y sigue el logo que había', async () => {
  const fromNginx = new Response('<html>413</html>', {
    status: 413,
    headers: { 'Content-Type': 'text/html' },
  })
  const { user } = openPage({ [GET]: ok(WITH_LOGO), [PUT]: fromNginx })

  await user.upload(await screen.findByLabelText('Cambiar logo'), anImage('512x512.png'))

  expect(await screen.findByText(TOO_HEAVY)).toBeTruthy()
  expect(installation.read().logoUrl).toBe(LOGO_URL)
  expect(screen.queryByText('Logo puesto.')).toBeNull()
})

test('AC-012: volver al de Open Garage pregunta antes, y se ve en el acto', async () => {
  const { api, user } = openPage({ [GET]: ok(WITH_LOGO), [DELETE]: noContent() })
  await user.click(await screen.findByRole('button', { name: BACK }))
  const asked = within(screen.getByRole('dialog'))
  expect(
    asked.getByText('La entrada, la cabecera y la pestaña vuelven al logo de Open Garage.'),
  ).toBeTruthy()
  await user.click(asked.getByRole('button', { name: 'Dejarlo' }))
  expect(routesSent(api)).not.toContain(DELETE)

  await user.click(screen.getByRole('button', { name: BACK }))
  await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: BACK }))

  await screen.findByText('Ha vuelto el logo de Open Garage.')
  expect(routesSent(api)).toContain(DELETE)
  expect(installation.read()).toEqual(AS_INSTALLED)
  expect(imageIn(screen.getByRole('banner'))).toBe(OPEN_GARAGE_LOGO)
  expect(previews()).toEqual([OPEN_GARAGE_LOGO, OPEN_GARAGE_ICON])
  expect(screen.getByLabelText('Poner otro logo')).toBeTruthy()
})

test('enseña lo que tiene el servidor, aunque el dispositivo recuerde otro', async () => {
  installation.note({ name: 'Motos Sol', logoUrl: null, iconUrl: null })
  openPage({ [GET]: ok({ ...PLAIN, name: 'Talleres Ruiz' }) })

  const field = await screen.findByLabelText<HTMLInputElement>('Nombre de la aplicación')

  expect(field.value).toBe('Talleres Ruiz')
  expect(installation.read().name).toBe('Talleres Ruiz')
})

test('se llega desde «Administración»', async () => {
  fakeApi({ [CURRENT]: ok(anAdminSession()) })
  renderApp('/administracion')

  const link = await screen.findByRole('link', { name: /^Nombre y logo/ })

  expect(link.getAttribute('href')).toBe(PAGE)
})

test('AC-304: a quien no administra, la dirección le dice que no existe', async () => {
  const owner = aSession({ account: { id: 'pepa', username: 'pepa', role: 'owner' } })
  const api = fakeApi({ [CURRENT]: ok(owner) })
  renderApp(PAGE)

  await screen.findByRole('heading', { name: 'Esta página no existe' })

  expect(routesSent(api)).toEqual([CURRENT])
})
