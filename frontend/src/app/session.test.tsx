import { act, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, expect, onTestFinished, test, vi } from 'vitest'

import {
  aSession,
  failure,
  fakeApi,
  HOME_VEHICLES,
  noContent,
  ok,
  unreachable,
} from '../test/fake-api'
import { renderApp } from '../test/render-app'
import { RESTORING_CHECK_MS } from './RestoringPage'
import { reloadAt } from './SessionProvider'

const CURRENT = 'GET /sessions/current'
const OPEN = 'POST /sessions'
const CLOSE = 'DELETE /sessions/current'
const CHANGE = 'PUT /accounts/me/password'
const closed = () => failure(401, 'unauthenticated')
const temporary = () => ok(aSession({ must_change_password: true }))
const restoring = () =>
  failure(503, 'service_unavailable', 'Se está restaurando una copia', { reason: 'restoring' })

const home = () => screen.findByRole('heading', { name: 'Taller Sur' })
const button = (name: string) => screen.getByRole('button', { name })
const field = (name: string) => screen.getByLabelText<HTMLInputElement>(name)

type User = ReturnType<typeof renderApp>['user']

async function signIn(user: User, password = 'una frase larga inventada') {
  await user.clear(await screen.findByLabelText('Usuario'))
  await user.type(field('Usuario'), 'lola')
  await user.type(field('Contraseña'), password)
  await user.click(button('Entrar'))
}

beforeEach(() => {
  vi.spyOn(reloadAt, 'signIn').mockImplementation(() => {})
  vi.spyOn(reloadAt, 'start').mockImplementation(() => {})
})
afterEach(() => void vi.restoreAllMocks())

test('AC-001: entra, ve su taller y sale', async () => {
  const api = fakeApi({ [CURRENT]: closed(), [OPEN]: ok(aSession(), 201), [CLOSE]: noContent() })
  const { user, path } = renderApp()
  await signIn(user)
  await home()
  expect(path()).toBe('/')
  expect(api.sent[1]?.body).toEqual({ username: 'lola', password: 'una frase larga inventada' })

  await user.click(button('Menú'))
  await user.click(button('Salir'))
  await waitFor(() => expect(reloadAt.signIn).toHaveBeenCalledOnce())
  expect(api.sent.at(-1)?.route).toBe(CLOSE)
  // Hasta que se recarga no queda nada del taller, ni un formulario que se vaya a perder.
  expect(screen.queryByText('Taller Sur')).toBeNull()
  expect(screen.queryByLabelText('Usuario')).toBeNull()
})

test('AC-002: con la contraseña temporal solo puede cambiarla, sin escribirla otra vez', async () => {
  const api = fakeApi({ [CURRENT]: closed(), [OPEN]: temporary(), [CHANGE]: noContent() })
  const { user, path } = renderApp('/coches/1')
  await signIn(user, 'k7mf-q2xr-9hdt-w4pb')
  await screen.findByRole('heading', { name: 'Elige tu contraseña' })
  expect(path()).toBe('/cuenta/contrasena')
  expect(screen.queryByLabelText('Contraseña actual')).toBeNull()
  expect(button('Salir')).toBeTruthy()

  await user.type(field('Contraseña nueva'), 'otra frase larga')
  await user.click(button('Cambiar la contraseña'))
  await waitFor(() => expect(path()).toBe('/coches/1'))
  expect(api.sent.find(({ route }) => route === CHANGE)?.body).toEqual({
    current_password: 'k7mf-q2xr-9hdt-w4pb',
    new_password: 'otra frase larga',
  })
})

test('AC-002: si se vuelve más tarde, sí se pide la temporal', async () => {
  fakeApi({ [CURRENT]: temporary(), [CHANGE]: noContent() })
  const { user, path } = renderApp('/cuenta/contrasena')
  await user.type(await screen.findByLabelText('Contraseña actual'), 'k7mf-q2xr-9hdt-w4pb')
  await user.type(field('Contraseña nueva'), 'otra frase larga')
  await user.click(button('Cambiar la contraseña'))
  await home()
  expect(path()).toBe('/')
})

test('AC-003: al entrar va a la dirección que se quería abrir', async () => {
  fakeApi({ [CURRENT]: closed(), [OPEN]: ok(aSession()) })
  const { user, path } = renderApp('/cuenta/contrasena')
  await signIn(user)
  await screen.findByRole('heading', { name: 'Cambiar la contraseña' })
  expect(path()).toBe('/cuenta/contrasena')
})

test('con la sesión abierta, /entrar lleva al inicio', async () => {
  fakeApi({ [CURRENT]: ok(aSession()) })
  const { path } = renderApp('/entrar')
  await home()
  expect(path()).toBe('/')
})

test('cambia su contraseña desde el menú', async () => {
  const api = fakeApi({ [CURRENT]: ok(aSession()), [CHANGE]: noContent() })
  const { user } = renderApp()
  await home()
  await user.click(button('Menú'))
  await user.click(screen.getByRole('link', { name: 'Cambiar la contraseña' }))
  await user.type(await screen.findByLabelText('Contraseña actual'), 'la de antes, larga')
  await user.type(field('Contraseña nueva'), 'otra frase larga')
  await user.click(button('Cambiar la contraseña'))
  await screen.findByText(/Contraseña cambiada/)
  expect(api.sent.at(-1)?.body).toMatchObject({ current_password: 'la de antes, larga' })
})

test('AC-201: un acceso fallido muestra el mensaje y conserva el usuario', async () => {
  const message = 'Usuario o contraseña incorrectos'
  fakeApi({ [CURRENT]: closed(), [OPEN]: failure(401, 'invalid_credentials', message) })
  const { user } = renderApp()
  await signIn(user)
  expect((await screen.findByRole('alert')).textContent).toContain(message)
  expect(field('Usuario').value).toBe('lola')
})

test('AC-202: el fallo de un campo sale junto a él, y el teclado va allí', async () => {
  const message = 'La contraseña nueva debe ser distinta de la actual'
  const details = { fields: ['body.new_password'] }
  fakeApi({
    [CURRENT]: ok(aSession()),
    [CHANGE]: failure(422, 'validation_error', message, details),
  })
  const { user } = renderApp('/cuenta/contrasena')
  await user.type(await screen.findByLabelText('Contraseña actual'), 'la misma de antes')
  await user.type(field('Contraseña nueva'), 'la misma de antes')
  await user.click(button('Cambiar la contraseña'))
  await screen.findByText(message)
  expect(document.activeElement).toBe(field('Contraseña nueva'))
  expect(document.activeElement?.getAttribute('aria-invalid')).toBe('true')
  expect(field('Contraseña actual').value).toBe('la misma de antes')
  expect(screen.queryByRole('alert')).toBeNull()
})

test('un fallo de la temporal, que no tiene campo a la vista, también se ve', async () => {
  const details = { fields: ['body.current_password'] }
  fakeApi({
    [CURRENT]: closed(),
    [OPEN]: temporary(),
    [CHANGE]: failure(422, 'validation_error', 'La actual no es correcta', details),
  })
  const { user } = renderApp()
  await signIn(user)
  await user.type(await screen.findByLabelText('Contraseña nueva'), 'otra frase larga')
  await user.click(button('Cambiar la contraseña'))
  expect((await screen.findByRole('alert')).textContent).toContain('La actual no es correcta')
})

test('AC-203: si al abrir no hay conexión, lo dice y se puede repetir', async () => {
  const api = fakeApi({ [CURRENT]: unreachable })
  const { user } = renderApp()
  expect((await screen.findByRole('alert')).textContent).toContain('No hay conexión')
  api.reply(CURRENT, ok(aSession()))
  await user.click(button('Volver a intentarlo'))
  await home()
})

test('AC-203: si falla al entrar, lo escrito sigue ahí', async () => {
  const api = fakeApi({ [CURRENT]: closed(), [OPEN]: unreachable })
  const { user } = renderApp()
  await signIn(user)
  await screen.findByRole('alert')
  api.reply(OPEN, ok(aSession()))
  await user.click(button('Entrar'))
  await home()
})

test('si no se puede salir, no se hace creer que se ha salido', async () => {
  fakeApi({ [CURRENT]: ok(aSession()), [CLOSE]: unreachable })
  const { user } = renderApp()
  await home()
  await user.click(button('Menú'))
  await user.click(button('Salir'))
  await screen.findByRole('alert')
  expect(reloadAt.signIn).not.toHaveBeenCalled()
})

test('AC-205: la sesión termina a mitad de un formulario y no se pierde lo escrito', async () => {
  const api = fakeApi({
    [CURRENT]: ok(aSession()),
    [CHANGE]: closed(),
    [OPEN]: ok(aSession()),
  })
  const { user } = renderApp('/cuenta/contrasena')
  await user.type(await screen.findByLabelText('Contraseña actual'), 'la de antes, larga')
  await user.type(field('Contraseña nueva'), 'otra frase larga')
  await user.click(button('Cambiar la contraseña'))
  await screen.findByRole('dialog', { name: 'Tu sesión ha terminado' })
  expect(field('Usuario').value).toBe('lola')
  expect(screen.queryByRole('alert')).toBeNull()
  await signIn(user)
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  expect(field('Contraseña nueva').value).toBe('otra frase larga')

  api.reply(CHANGE, noContent())
  await user.click(button('Cambiar la contraseña'))
  await screen.findByText(/Contraseña cambiada/)
  expect(reloadAt.start).not.toHaveBeenCalled()
})

test('AC-205: al volver a entrar se empieza en la contraseña', async () => {
  fakeApi({ [CURRENT]: ok(aSession()), [CHANGE]: closed() })
  const { user } = renderApp('/cuenta/contrasena')
  await user.type(await screen.findByLabelText('Contraseña actual'), 'la de antes, larga')
  await user.type(field('Contraseña nueva'), 'otra frase larga')
  await user.click(button('Cambiar la contraseña'))
  await screen.findByRole('dialog', { name: 'Tu sesión ha terminado' })
  expect(document.activeElement).toBe(field('Contraseña'))
})

test('AC-205: si entra otra cuenta, empieza de cero', async () => {
  const other = aSession({ account: { id: 'otra', username: 'paco', role: 'owner' } })
  fakeApi({ [CURRENT]: ok(aSession()), [CHANGE]: closed(), [OPEN]: ok(other) })
  const { user } = renderApp('/cuenta/contrasena')
  await user.type(await screen.findByLabelText('Contraseña actual'), 'la de antes, larga')
  await user.type(field('Contraseña nueva'), 'otra frase larga')
  await user.click(button('Cambiar la contraseña'))
  await screen.findByRole('dialog')
  await signIn(user)
  await waitFor(() => expect(reloadAt.start).toHaveBeenCalledOnce())
  expect(screen.getByRole('dialog')).toBeTruthy()
})

test('AC-208: una dirección inventada lo dice y ofrece ir al inicio', async () => {
  fakeApi({ [CURRENT]: ok(aSession()) })
  const { user } = renderApp('/no-existe')
  await screen.findByRole('heading', { name: 'Esta página no existe' })
  await user.click(screen.getByRole('link', { name: 'Ir al inicio' }))
  await home()
})

test('AC-302: si el navegador recupera la página, se comprueba la sesión antes de verla', async () => {
  const api = fakeApi({ [CURRENT]: ok(aSession()) })
  renderApp()
  await home()
  api.reply(CURRENT, closed())
  act(() => {
    window.dispatchEvent(new PageTransitionEvent('pageshow', { persisted: true }))
  })
  expect(screen.queryByRole('heading', { name: 'Taller Sur' })).toBeNull()
  await screen.findByLabelText('Usuario')
})

test('la pestaña dice qué pantalla es, sin el nombre del taller', async () => {
  fakeApi({ [CURRENT]: ok(aSession()) })
  const { user } = renderApp()
  await home()
  expect(document.title).toBe('Open Garage')
  await user.click(button('Menú'))
  await user.click(screen.getByRole('link', { name: 'Cambiar la contraseña' }))
  const heading = await screen.findByRole('heading', { name: 'Cambiar la contraseña' })
  expect(document.title).toBe('Cambiar la contraseña - Open Garage')
  expect(document.activeElement).toBe(heading)
  await user.click(button('Volver'))
  await home()
})

test('AC-031: el manual se abre desde el menú, sin salir de la web', async () => {
  fakeApi({ [CURRENT]: ok(aSession()) })
  const { user } = renderApp()
  await home()
  await user.click(button('Menú'))
  const link = screen.getByRole<HTMLAnchorElement>('link', { name: 'Manual de uso' })
  expect(link.getAttribute('href')).toBe('/manual-de-uso.pdf')
  expect(link.target).toBe('_blank')
})

test('AC-204: si falla la propia web, no se queda en blanco', async () => {
  vi.spyOn(console, 'error').mockImplementation(() => {})
  fakeApi({ [CURRENT]: ok({ ...aSession(), workshop: null }) })
  const { user } = renderApp()
  await screen.findByRole('heading', { name: 'Algo ha fallado' })
  await user.click(button('Volver al inicio'))
  expect(reloadAt.start).toHaveBeenCalledOnce()
})

// --- Mientras se restaura una copia (AC-306)

const notice = () => screen.findByRole('heading', { name: 'Se está restaurando una copia' })
const nextCheck = () => act(() => vi.advanceTimersByTimeAsync(RESTORING_CHECK_MS))

function withFakeTimers() {
  vi.useFakeTimers({ shouldAdvanceTime: true })
  onTestFinished(() => void vi.useRealTimers())
}

test('AC-306: al abrir la web lo dice, sin menú ni formulario, y espera', async () => {
  withFakeTimers()
  const api = fakeApi({ [CURRENT]: restoring() })
  renderApp('/coches/1')
  await notice()
  expect(screen.getByText(/Vuelve a intentarlo en unos minutos/)).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'Menú' })).toBeNull()
  expect(screen.queryByLabelText('Usuario')).toBeNull()

  await nextCheck()
  api.reply(CURRENT, unreachable)
  await nextCheck()
  expect(api.sent.filter(({ route }) => route === CURRENT)).toHaveLength(3)
  expect(reloadAt.start).not.toHaveBeenCalled()
})

test('AC-306: al terminar, la web empieza de cero', async () => {
  withFakeTimers()
  const api = fakeApi({ [CURRENT]: restoring() })
  renderApp()
  await notice()
  api.reply(CURRENT, closed())
  await nextCheck()
  expect(reloadAt.start).toHaveBeenCalledOnce()
})

test('AC-306: si empieza mientras se usa, la pantalla cambia', async () => {
  fakeApi({ [CURRENT]: ok(aSession()), [HOME_VEHICLES]: restoring() })
  renderApp()
  await notice()
  expect(screen.queryByRole('heading', { name: 'Taller Sur' })).toBeNull()
  expect(screen.queryByRole('button', { name: 'Menú' })).toBeNull()
})
