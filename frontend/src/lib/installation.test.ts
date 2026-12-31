import { afterEach, beforeEach, expect, test } from 'vitest'

import { failure, fakeApi, ok, unreachable } from '../test/fake-api'
import {
  AS_INSTALLED,
  InstallationStore,
  startInstallation,
  type Installation,
} from './installation'

const GET = 'GET /installation'
const RUIZ: Installation = {
  name: 'Talleres Ruiz',
  logoUrl: '/api/v1/installation/logo?v=9c1f0a7e',
  iconUrl: '/api/v1/installation/icon?v=9c1f0a7e',
}
const AS_SENT = {
  name: 'Talleres Ruiz',
  logo_url: '/api/v1/installation/logo?v=9c1f0a7e',
  icon_url: '/api/v1/installation/icon?v=9c1f0a7e',
}

const remember = (value: unknown) => localStorage.setItem('instalacion', JSON.stringify(value))

function addTabIcon(): HTMLLinkElement {
  const link = document.createElement('link')
  link.rel = 'icon'
  link.type = 'image/svg+xml'
  link.href = '/favicon.svg'
  document.head.append(link)
  return link
}

beforeEach(() => localStorage.clear())

afterEach(() => {
  document.head.querySelectorAll('link').forEach((link) => link.remove())
  document.title = ''
})

test('en un dispositivo que nunca la ha abierto, se llama «Open Garage» y no tiene logo', () => {
  expect(new InstallationStore().read()).toEqual({
    name: 'Open Garage',
    logoUrl: null,
    iconUrl: null,
  })
})

test('AC-107: recuerda el nombre y el logo de la última vez', () => {
  remember(RUIZ)

  expect(new InstallationStore().read()).toEqual(RUIZ)
})

test.each([
  ['algo que no es JSON', '{'],
  ['otra cosa', JSON.stringify(['Talleres Ruiz'])],
  ['un nombre vacío', JSON.stringify({ ...RUIZ, name: '' })],
  ['una imagen de otro sitio', JSON.stringify({ ...RUIZ, logoUrl: 'https://otro.ejemplo/logo' })],
  ['una imagen que no es texto', JSON.stringify({ ...RUIZ, iconUrl: 7 })],
])('si lo recordado es %s, no lo usa', (_, saved) => {
  localStorage.setItem('instalacion', saved)

  expect(new InstallationStore().read()).toEqual(AS_INSTALLED)
})

test('pide el de ahora, avisa y lo recuerda para la próxima vez', async () => {
  const api = fakeApi({ [GET]: ok(AS_SENT) })
  const store = new InstallationStore()
  const seen: Installation[] = []
  store.subscribe(() => seen.push(store.read()))

  await store.load()

  expect(api.sent).toEqual([{ route: GET, body: undefined }])
  expect([store.read(), seen]).toEqual([RUIZ, [RUIZ]])
  expect(new InstallationStore().read()).toEqual(RUIZ)
})

test.each([
  ['el servidor falla', () => failure(500, 'internal_error')],
  ['no hay conexión', unreachable],
])('AC-108: si %s, sigue con lo que recuerda', async (_, reply) => {
  fakeApi({ [GET]: reply })
  remember(RUIZ)
  const store = new InstallationStore()

  await store.load()

  expect(store.read()).toEqual(RUIZ)
})

test('al abrir, la pestaña lleva lo recordado antes de que llegue nada', async () => {
  let answer: (reply: Response) => void = () => {}
  fakeApi({ [GET]: () => new Promise<Response>((resolve) => (answer = resolve)) })
  remember(RUIZ)
  const link = addTabIcon()

  const started = startInstallation(new InstallationStore())

  expect([document.title, link.getAttribute('href'), link.type]).toEqual([
    'Talleres Ruiz',
    RUIZ.iconUrl,
    'image/png',
  ])
  answer(ok({ ...AS_SENT, logo_url: null, icon_url: null }))
  await started
  expect([link.getAttribute('href'), link.type]).toEqual(['/favicon.svg', 'image/svg+xml'])
})

test('el icono cambia en el acto con el logo', async () => {
  const link = addTabIcon()
  const store = new InstallationStore()
  fakeApi({ [GET]: ok({ ...AS_SENT, logo_url: null, icon_url: null }) })
  await startInstallation(store)
  expect(link.getAttribute('href')).toBe('/favicon.svg')

  store.note(RUIZ)

  expect(link.getAttribute('href')).toBe(RUIZ.iconUrl)
})
