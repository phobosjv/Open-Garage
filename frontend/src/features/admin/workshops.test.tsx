import { screen, waitFor, within } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'

import type { Role } from '../../lib/api-types'
import {
  aPage,
  aSession,
  aWorkshop,
  anAccount,
  anAdminSession,
  failure,
  fakeApi,
  ok,
  unreachable,
} from '../../test/fake-api'
import { renderApp } from '../../test/render-app'

const CURRENT = 'GET /sessions/current'
const LIST = 'GET /workshops?limit=50&offset=0'
const CREATE = 'POST /workshops'
const PASSWORD = 'k7mf-q2xr-9hdt-w4pb'
const CREATED = {
  workshop: aWorkshop(),
  owner: anAccount({ must_change_password: true }),
  temporary_password: PASSWORD,
  temporary_password_expires_at: '2027-01-02T10:00:00Z',
}

const button = (name: string) => screen.getByRole('button', { name })
const field = (name: string) => screen.getByLabelText<HTMLInputElement>(name)
const invitation = () => screen.findByRole('region', { name: 'Invitación' })

type User = ReturnType<typeof renderApp>['user']

afterEach(() => void vi.unstubAllGlobals())

function openForm(replies: Parameters<typeof fakeApi>[0] = {}) {
  const api = fakeApi({ [CURRENT]: ok(anAdminSession()), [CREATE]: ok(CREATED, 201), ...replies })
  return { api, ...renderApp('/administracion/talleres/nuevo') }
}

async function create(user: User) {
  await user.type(await screen.findByLabelText('Nombre del taller'), 'Motos Luz')
  await user.type(field('Usuario de su responsable'), 'paco')
  await user.click(button('Crear taller'))
}

test('del menú a los talleres, con lo que hay que saber de cada uno', async () => {
  const own = aWorkshop({ id: aSession().workshop.id, name: 'Taller Sur' })
  const closed = aWorkshop({ id: 'taller-2', name: 'Zona Motor', is_active: false })
  fakeApi({ [CURRENT]: ok(anAdminSession()), [LIST]: aPage([aWorkshop(), own, closed]) })
  const { user } = renderApp()
  await user.click(await screen.findByRole('button', { name: 'Menú' }))
  await user.click(screen.getByRole('link', { name: 'Administración' }))
  await user.click(await screen.findByRole('link', { name: /^Talleres/ }))
  const rows = await screen.findAllByRole('listitem')
  expect(rows.map((row) => row.textContent)).toEqual([
    'Motos Luz',
    'Taller SurEl tuyo',
    'Zona MotorDesactivado',
  ])
  expect(within(rows[0]!).getByRole('link').getAttribute('href')).toBe(
    '/administracion/talleres/taller-1',
  )
})

test('AC-101: «Ver más» trae los siguientes', async () => {
  const [first, second] = ['uno', 'dos'].map((name) => aWorkshop({ id: name, name }))
  fakeApi({
    [CURRENT]: ok(anAdminSession()),
    [LIST]: aPage([first], 2),
    'GET /workshops?limit=50&offset=1': aPage([first, second], 2),
  })
  const { user } = renderApp('/administracion/talleres')
  await user.click(await screen.findByRole('button', { name: 'Ver más' }))
  await screen.findByText('dos')
  expect(screen.getAllByRole('listitem')).toHaveLength(2)
  expect(screen.queryByRole('button', { name: 'Ver más' })).toBeNull()
})

test.each<[Role, string]>([
  ['user', '/administracion'],
  ['owner', '/administracion/talleres'],
  ['owner', '/administracion/talleres/nuevo'],
  ['owner', '/administracion/talleres/taller-1'],
])('AC-301: para %s, %s no existe, y no se pregunta nada', async (role, path) => {
  const account = { id: 'lola', username: 'lola', role }
  const api = fakeApi({ [CURRENT]: ok(aSession({ account })) })
  const { user } = renderApp(path)
  await screen.findByRole('heading', { name: 'Esta página no existe' })
  expect(api.sent.map(({ route }) => route)).toEqual([CURRENT])

  await user.click(screen.getByRole('link', { name: 'Ir al inicio' }))
  await user.click(await screen.findByRole('button', { name: 'Menú' }))
  expect(screen.queryByRole('link', { name: 'Administración' })).toBeNull()
})

test('AC-001: crea un taller y ve la invitación', async () => {
  const { api, user, path } = openForm({ [LIST]: aPage([aWorkshop()]) })
  await create(user)
  const card = await invitation()
  expect(api.sent.at(-1)).toEqual({
    route: CREATE,
    body: { name: 'Motos Luz', owner_username: 'paco' },
  })
  expect(card.textContent).toContain('Usuario: paco')
  expect(card.textContent).toContain(`Contraseña temporal: ${PASSWORD}`)
  expect(card.textContent).toContain('Vale hasta el 2 de enero')
  expect(card.textContent).toContain('No se volverá a ver')
  // AC-402: el teclado va a lo que se acaba de hacer, y se anuncia.
  expect(document.activeElement).toBe(screen.getByRole('status'))
  expect(document.activeElement?.textContent).toContain('«Motos Luz» ya está creado')

  // AC-102: al salir no queda nada, tampoco al volver.
  expect(path()).toBe('/administracion/talleres/nuevo')
  await user.click(button('Ver los talleres'))
  await screen.findByRole('link', { name: 'Motos Luz' })
  expect(document.body.textContent).not.toContain(PASSWORD)
})

test('AC-102: al volver atrás está el formulario vacío, sin la contraseña', async () => {
  const { user, router } = openForm({ [LIST]: aPage([aWorkshop()]) })
  await create(user)
  await invitation()
  await router.navigate('/administracion/talleres')
  await screen.findByRole('link', { name: 'Motos Luz' })
  await router.navigate(-1)
  await screen.findByLabelText('Nombre del taller')
  expect(field('Nombre del taller').value).toBe('')
  expect(document.body.textContent).not.toContain(PASSWORD)
})

test('AC-103: desde el propio equipo, avisa de que falta la dirección', async () => {
  const { user } = openForm()
  await create(user)
  const card = await invitation()
  expect(card.textContent).toContain('Falta la dirección')
  expect(card.textContent).not.toContain('localhost')
})

test('AC-105: pulsar dos veces crea uno solo', async () => {
  let answer: (response: Response) => void = () => {}
  const waiting = () => new Promise<Response>((resolve) => (answer = resolve))
  const { api, user } = openForm({ [CREATE]: waiting })
  await create(user)
  await user.click(button('Creando…'))
  await user.type(field('Nombre del taller'), '{Enter}')
  answer(ok(CREATED, 201))
  await invitation()
  expect(api.sent.filter(({ route }) => route === CREATE)).toHaveLength(1)
})

test.each([
  ['name', 'Nombre del taller', 'Ya hay un taller con ese nombre'],
  ['owner_username', 'Usuario de su responsable', 'Ese nombre de usuario está ocupado'],
])('AC-201: si %s está ocupado, se dice junto a su campo', async (name, label, message) => {
  const details = { fields: [`body.${name}`] }
  const { user } = openForm({ [CREATE]: failure(409, 'conflict', message, details) })
  await create(user)
  await screen.findByText(message)
  expect(document.activeElement).toBe(field(label))
  expect(field('Nombre del taller').value).toBe('Motos Luz')
  expect(field('Usuario de su responsable').value).toBe('paco')
  expect(screen.queryByRole('alert')).toBeNull()
})

test('AC-203: si se corta al crear, manda a mirarlo a la lista y no pierde lo escrito', async () => {
  const { user } = openForm({ [CREATE]: unreachable })
  await create(user)
  const alert = await screen.findByRole('alert')
  expect(alert.textContent).toContain('No se sabe si ha llegado a crearse')
  expect(within(alert).getByRole('link', { name: 'Ver los talleres' })).toBeTruthy()
  expect(field('Nombre del taller').value).toBe('Motos Luz')
})

test('un fallo que sí contesta el servidor no hace dudar', async () => {
  const { user } = openForm({ [CREATE]: failure(503, 'service_unavailable', 'Espera un poco') })
  await create(user)
  const alert = await screen.findByRole('alert')
  expect(alert.textContent).toBe('Espera un poco')
})

test('al salir a medias se pregunta; con el taller ya creado, no', async () => {
  const { user, path } = openForm({ [LIST]: aPage([aWorkshop()]) })
  await user.type(await screen.findByLabelText('Nombre del taller'), 'Mo')
  await user.click(button('Volver'))
  const question = await screen.findByRole('dialog', { name: '¿Salir sin guardar?' })
  await user.click(within(question).getByRole('button', { name: 'Seguir aquí' }))
  await user.type(field('Usuario de su responsable'), 'paco')
  await user.click(button('Crear taller'))
  await invitation()
  await user.click(button('Volver'))
  await waitFor(() => expect(path()).toBe('/administracion/talleres'))
})

test('AC-002: copia el texto entero, y lo dice', async () => {
  const { user } = openForm()
  await create(user)
  await invitation()
  await user.click(button('Copiar'))
  await screen.findByText(/^Copiado/)
  const copied = await navigator.clipboard.readText()
  expect(copied).toMatch(/^Open Garage\nUsuario: paco\nContraseña temporal: k7mf-q2xr-9hdt-w4pb\n/)
})

test('AC-204: si no se puede copiar, lo dice y el texto sigue ahí', async () => {
  const { user } = openForm()
  await create(user)
  const card = await invitation()
  vi.spyOn(navigator.clipboard, 'writeText').mockRejectedValue(new DOMException('No'))
  await user.click(button('Copiar'))
  expect((await screen.findByRole('alert')).textContent).toContain('Selecciona el texto')
  expect(card.textContent).toContain(PASSWORD)
})

test('AC-002: «Enviar» sale solo si el dispositivo puede, y cerrarlo no es un fallo', async () => {
  const share = vi.fn().mockRejectedValue(new DOMException('Cerrado', 'AbortError'))
  const { user } = openForm()
  await create(user)
  await invitation()
  expect(screen.queryByRole('button', { name: 'Enviar' })).toBeNull()

  Object.defineProperty(navigator, 'share', { value: share, configurable: true })
  try {
    await user.click(button('Copiar'))
    await user.click(await screen.findByRole('button', { name: 'Enviar' }))
    expect(share).toHaveBeenCalledWith({ text: await navigator.clipboard.readText() })
    expect(screen.queryByRole('alert')).toBeNull()

    share.mockRejectedValue(new DOMException('No', 'NotAllowedError'))
    await user.click(button('Enviar'))
    expect((await screen.findByRole('alert')).textContent).toContain('No se ha podido enviar')
  } finally {
    Reflect.deleteProperty(navigator, 'share')
  }
})
