import { screen, waitFor, within } from '@testing-library/react'
import { expect, test } from 'vitest'

import {
  aCategory,
  aDocument,
  aFile,
  aModel,
  aPage,
  aSession,
  aVehicle,
  CATEGORIES,
  failure,
  fakeApi,
  ok,
  unreachable,
  UPLOAD,
} from '../../test/fake-api'
import { renderApp } from '../../test/render-app'

const UPLOAD_PAGE = '/documentos/subir'
const BRANDS = 'GET /vehicle-brands?limit=100&offset=0'
const NEW = aDocument({ id: 'nuevo', title: 'Frenos ibiza v2', vehicle_ids: ['coche-1'] })
const REPLIES = {
  'GET /sessions/current': ok(aSession()),
  'GET /document-settings': ok({ max_upload_mb: 1 }),
  [CATEGORIES]: aPage([aCategory(), aCategory({ id: 'frenos', name: 'Frenos' })]),
  'GET /vehicles/coche-1': ok(aVehicle()),
  'GET /documents/nuevo': ok(NEW),
  [UPLOAD]: ok(NEW, 201),
}

type User = ReturnType<typeof renderApp>['user']

const aPdf = (name = 'frenos_ibiza_v2.pdf') => aFile(name)
const chooser = (name = 'Elegir un fichero') => screen.findByLabelText<HTMLInputElement>(name)
const field = (name: string) => screen.getByLabelText<HTMLInputElement>(name)
const button = (name: string) => screen.getByRole('button', { name })

/** Contesta cuando se le dice. */
function slowReply() {
  let answer: (response: Response) => void = () => undefined
  const reply = () => new Promise<Response>((resolve) => (answer = resolve))
  return { reply, answer: (response: Response) => answer(response) }
}

/** Desde la ficha del coche, que ya lo trae elegido. */
async function openFromVehicle(user: User) {
  await user.click(await screen.findByRole('link', { name: 'Subir documento' }))
}

async function fillIn(user: User) {
  await user.upload(await chooser(), aPdf())
  await user.selectOptions(field('Qué es'), 'Manual')
  await user.selectOptions(field('De qué trata'), 'Frenos')
}

const everything = () => screen.getByRole('checkbox', { name: 'Todos los coches' })

/** Sin un coche ya elegido, hay que decir para qué coches sirve (DOC-R002). */
async function forEveryCar(user: User) {
  await user.click(everything())
}

async function pickBrand(user: User, name: string) {
  await user.click(button('Añadir marca'))
  const dialog = await screen.findByRole('dialog', { name: 'Elige la marca' })
  await user.click(await within(dialog).findByRole('button', { name }))
}

test('AC-015: desde la ficha de un coche, con él ya elegido', async () => {
  const slow = slowReply()
  const api = fakeApi({ ...REPLIES, [UPLOAD]: slow.reply })
  const { user, path } = renderApp('/coches/coche-1')
  await openFromVehicle(user)
  await fillIn(user)
  expect(path()).toBe(UPLOAD_PAGE)
  expect(field('Título').value).toBe('Frenos ibiza v2')
  expect(button('Quitar Ibiza rojo')).toBeTruthy()

  await user.click(button('Subir documento'))
  await waitFor(() => expect(api.lastUpload()).toBeTruthy())
  api.lastUpload()?.progress(0.5)
  expect(await screen.findByText(/^Subiendo: 50 %/)).toBeTruthy()
  expect(field('Título').matches(':disabled')).toBe(true)
  // Con todo enviado, cancelar ya no serviría.
  api.lastUpload()?.progress(1)
  expect(await screen.findByText(/^Enviado/)).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'Cancelar' })).toBeNull()

  slow.answer(ok(NEW, 201))
  expect(await screen.findByRole('heading', { name: 'Frenos ibiza v2' })).toBeTruthy()
  expect(path()).toBe('/documentos/nuevo')
  const form = api.sent.find(({ route }) => route === UPLOAD)?.body as FormData
  const sent = [...form.entries()].map(([name, value]) =>
    value instanceof File ? [name, value.name] : [name, value],
  )
  expect(sent).toEqual([
    ['title', 'Frenos ibiza v2'],
    ['kind', 'manual'],
    ['category_id', 'frenos'],
    ['is_general', 'false'],
    ['vehicle_ids', 'coche-1'],
    ['file', 'frenos_ibiza_v2.pdf'],
  ])
})

test('AC-032: hay que decir para qué coches sirve, y «Todos los coches» quita marcas y modelos', async () => {
  const withBrand = aDocument({ ...NEW, vehicle_ids: [], brands: ['Suzuki'] })
  const api = fakeApi({
    ...REPLIES,
    [BRANDS]: aPage([{ name: 'Citroën' }, { name: 'Suzuki' }]),
    'GET /vehicle-models?q=ibiza&limit=20&offset=0': aPage([aModel()]),
    'GET /documents/nuevo': ok(withBrand),
    [UPLOAD]: ok(withBrand, 201),
  })
  const { user } = renderApp(UPLOAD_PAGE)
  await fillIn(user)
  await user.click(button('Subir documento'))
  expect(await screen.findByText(/^Elige para qué coches sirve/)).toBeTruthy()
  await waitFor(() => expect(document.activeElement).toBe(everything()))
  expect(api.lastUpload()).toBeUndefined()

  await pickBrand(user, 'Citroën')
  await user.click(button('Añadir modelo'))
  await user.type(field('Marca, modelo o motor'), 'ibiza')
  await user.click(await screen.findByRole('button', { name: /^SEAT Ibiza/ }))
  await user.click(everything())
  expect(screen.queryByRole('button', { name: /^Quitar/ })).toBeNull()
  expect(screen.queryByRole('button', { name: 'Añadir marca' })).toBeNull()

  await user.click(everything())
  await pickBrand(user, 'Suzuki')
  await user.click(button('Subir documento'))
  await screen.findByRole('heading', { name: 'Frenos ibiza v2' })
  const form = api.sent.find(({ route }) => route === UPLOAD)?.body as FormData
  expect([form.get('is_general'), form.getAll('brands')]).toEqual(['false', ['Suzuki']])
  const fits = screen.getByRole('heading', { name: 'Sirve para' }).parentElement!
  expect(within(fits).getByText(/^Suzuki/).textContent).toBe('SuzukiTodos sus coches')
})

test('el dispositivo ofrece los tipos admitidos, también por su nombre técnico', async () => {
  fakeApi(REPLIES)
  renderApp(UPLOAD_PAGE)
  const offered = (await chooser()).accept.split(',')
  for (const kind of ['application/pdf', 'image/jpeg', 'text/plain', '.docx', '.xlsx']) {
    expect(offered).toContain(kind)
  }
  // Un Word y un Excel. En Android, con solo la extensión pueden no dejarse elegir.
  expect(offered.filter((one) => one.includes('openxmlformats'))).toHaveLength(2)
  const camera = await chooser('Hacer una foto')
  expect([camera.accept, camera.getAttribute('capture')]).toEqual(['image/*', 'environment'])
})

test('al terminar no se pregunta si salir, y al volver no reaparece el formulario', async () => {
  fakeApi(REPLIES)
  const { user, path, router } = renderApp('/coches/coche-1')
  await openFromVehicle(user)
  await fillIn(user)
  await user.click(button('Subir documento'))
  await waitFor(() => expect(path()).toBe('/documentos/nuevo'))
  await router.navigate(-1)
  await waitFor(() => expect(path()).toBe('/coches/coche-1'))
})

test('si el coche ya no está, se puede subir igual', async () => {
  fakeApi({ ...REPLIES, 'GET /vehicles/coche-1': failure(404, 'not_found') })
  const { router, user } = renderApp()
  await router.navigate(UPLOAD_PAGE, { state: { vehicleId: 'coche-1' } })
  await user.upload(await chooser(), aPdf())
  expect(screen.queryByRole('button', { name: /^Quitar/ })).toBeNull()
})

test('se eligen varios coches y modelos, y se quitan', async () => {
  const other = aVehicle({ id: 'coche-2', alias: 'Vespa' })
  const api = fakeApi({
    ...REPLIES,
    'GET /vehicles?archived=false&limit=24&offset=0': aPage([aVehicle(), other]),
    'GET /vehicle-models?q=ibiza&limit=20&offset=0': aPage([aModel()]),
  })
  const { user } = renderApp(UPLOAD_PAGE)
  await fillIn(user)
  for (const name of ['Ibiza rojo', 'Vespa', 'Vespa']) {
    await user.click(button('Añadir coche'))
    const dialog = await screen.findByRole('dialog')
    await user.click(await within(dialog).findByRole('button', { name: new RegExp(name) }))
  }
  await user.click(button('Añadir modelo'))
  await user.type(field('Marca, modelo o motor'), 'ibiza')
  await user.click(await screen.findByRole('button', { name: /^SEAT Ibiza/ }))
  await user.click(button('Quitar Ibiza rojo'))
  expect(document.activeElement).toBe(button('Añadir coche'))
  await user.click(button('Subir documento'))
  await screen.findByRole('heading', { name: 'Frenos ibiza v2' })
  const form = api.sent.find(({ route }) => route === UPLOAD)?.body as FormData
  expect(form.getAll('vehicle_ids')).toEqual(['coche-2'])
  expect(form.getAll('model_ids')).toEqual(['modelo-1'])
})

test('AC-206: lo que no se admite se dice sin enviar nada, y se puede elegir otro', async () => {
  const api = fakeApi(REPLIES)
  const { user } = renderApp(UPLOAD_PAGE)
  const input = await chooser()
  input.accept = ''
  await user.upload(input, aFile('video.mp4', 'video/mp4'))
  expect((await screen.findByRole('alert')).textContent).toContain('Solo se admiten PDF')
  const large = aFile('x.pdf', 'application/pdf', 2 ** 20 + 1)
  await user.upload(await chooser(), large)
  expect(await screen.findByText('El documento supera el máximo de 1 MB')).toBeTruthy()
  await user.upload(await chooser(), aPdf())
  expect(screen.queryByRole('alert')).toBeNull()
  // Uno que no vale tampoco quita el que ya había.
  await user.upload(await chooser('Elegir otro'), large)
  expect(await screen.findByText('El documento supera el máximo de 1 MB')).toBeTruthy()
  expect(screen.getByRole('group', { name: 'frenos_ibiza_v2.pdf' })).toBeTruthy()
  expect(api.sent.some(({ route }) => route === UPLOAD)).toBe(false)
})

test('AC-206: lo que solo descubre el servidor sale junto al fichero, con el teclado', async () => {
  const details = { fields: ['body.file'] }
  const text = 'No se admiten documentos con macros'
  fakeApi({ ...REPLIES, [UPLOAD]: failure(422, 'validation_error', text, details) })
  const { user } = renderApp(UPLOAD_PAGE)
  await fillIn(user)
  await forEveryCar(user)
  await user.click(button('Subir documento'))
  const card = await screen.findByRole('group', { name: 'frenos_ibiza_v2.pdf' })
  expect(await within(card).findByText(text)).toBeTruthy()
  await waitFor(() => expect(document.activeElement).toBe(card))
  // Lo que se dijo de uno no vale para el siguiente. Lo demás no se pierde.
  await user.upload(await chooser('Elegir otro'), aPdf('otro.pdf'))
  expect(screen.queryByText(text)).toBeNull()
  expect(field('Título').value).toBe('Otro')
  expect(field('Qué es').value).toBe('manual')
})

test('AC-205: si la sesión ha terminado, se sabe sin enviar el fichero, y nada se pierde', async () => {
  const api = fakeApi(REPLIES)
  const { user } = renderApp(UPLOAD_PAGE)
  await fillIn(user)
  await forEveryCar(user)
  api.reply('GET /document-settings', failure(401, 'unauthenticated'))
  await user.click(button('Subir documento'))
  expect(await screen.findByRole('dialog', { name: 'Tu sesión ha terminado' })).toBeTruthy()
  expect(api.lastUpload()).toBeUndefined()
  expect(field('Título').value).toBe('Frenos ibiza v2')
})

test('AC-206: si han bajado el máximo mientras tanto, tampoco se envía', async () => {
  const api = fakeApi({ ...REPLIES, 'GET /document-settings': ok({ max_upload_mb: 9 }) })
  const { user } = renderApp(UPLOAD_PAGE)
  await user.upload(await chooser(), aFile('x.pdf', 'application/pdf', 2 ** 21))
  await user.selectOptions(field('Qué es'), 'Manual')
  await user.selectOptions(field('De qué trata'), 'Frenos')
  await forEveryCar(user)
  api.reply('GET /document-settings', ok({ max_upload_mb: 1 }))
  await user.click(button('Subir documento'))
  expect(await screen.findByText('El documento supera el máximo de 1 MB')).toBeTruthy()
  expect(api.lastUpload()).toBeUndefined()
})

test('AC-209: si el fichero ha cambiado, se pide elegirlo otra vez, sin enviar nada', async () => {
  const api = fakeApi(REPLIES)
  const { user } = renderApp(UPLOAD_PAGE)
  await user.upload(await chooser(), aFile('frenos_ibiza_v2.pdf', 'application/pdf', 9))
  await user.selectOptions(field('Qué es'), 'Manual')
  await user.selectOptions(field('De qué trata'), 'Frenos')
  await forEveryCar(user)
  await user.click(button('Subir documento'))
  expect(await screen.findByText(/^Ese fichero ha cambiado o ya no está/)).toBeTruthy()
  expect(api.lastUpload()).toBeUndefined()
  expect(field('Título').value).toBe('Frenos ibiza v2')
})

test('el tamaño lo puede rechazar nginx, que no contesta como la API', async () => {
  const nginx = new Response('<html>413</html>', { status: 413 })
  fakeApi({ ...REPLIES, [UPLOAD]: nginx })
  const { user } = renderApp(UPLOAD_PAGE)
  await fillIn(user)
  await forEveryCar(user)
  await user.click(button('Subir documento'))
  expect(await screen.findByText('El documento supera el máximo de 1 MB')).toBeTruthy()
})

test('AC-109: al cancelar se vuelve al formulario, con todo lo escrito', async () => {
  const api = fakeApi({ ...REPLIES, [UPLOAD]: slowReply().reply })
  const { user } = renderApp(UPLOAD_PAGE)
  await fillIn(user)
  await forEveryCar(user)
  await user.click(button('Subir documento'))
  await waitFor(() => expect(api.lastUpload()).toBeTruthy())
  await user.click(button('Cancelar'))
  expect(await screen.findByRole('button', { name: 'Subir documento' })).toBeTruthy()
  expect(api.lastUpload()?.isAborted).toBe(true)
  expect(screen.queryByRole('alert')).toBeNull()
  expect(field('Título').value).toBe('Frenos ibiza v2')
  expect(field('De qué trata').value).toBe('frenos')
  await waitFor(() => expect(document.activeElement).toBe(button('Subir documento')))
})

test('AC-110: salir con un fichero elegido pregunta antes, y corta el envío', async () => {
  const api = fakeApi({ ...REPLIES, [UPLOAD]: slowReply().reply })
  const { user, path } = renderApp(UPLOAD_PAGE)
  await chooser()
  await user.click(screen.getByRole('button', { name: 'Volver' }))
  await waitFor(() => expect(path()).toBe('/'))

  await user.click(await screen.findByRole('link', { name: 'Subir documento' }))
  await fillIn(user)
  await forEveryCar(user)
  await user.click(button('Subir documento'))
  await waitFor(() => expect(api.lastUpload()).toBeTruthy())
  await user.click(button('Volver'))
  const dialog = await screen.findByRole('dialog', { name: '¿Salir sin guardar?' })
  expect(api.lastUpload()?.isAborted).toBe(false)
  await user.click(within(dialog).getByRole('button', { name: /^Salir/ }))
  await waitFor(() => expect(path()).toBe('/'))
  await waitFor(() => expect(api.lastUpload()?.isAborted).toBe(true))
})

test('AC-203: sin conexión, lo escrito sigue ahí y se puede repetir', async () => {
  const api = fakeApi({ ...REPLIES, [UPLOAD]: unreachable })
  const { user, path } = renderApp(UPLOAD_PAGE)
  await fillIn(user)
  await forEveryCar(user)
  await user.click(button('Subir documento'))
  expect((await screen.findByRole('alert')).textContent).toContain('No hay conexión')
  expect(field('Título').value).toBe('Frenos ibiza v2')
  api.reply(UPLOAD, ok(NEW, 201))
  await user.click(button('Subir documento'))
  await waitFor(() => expect(path()).toBe('/documentos/nuevo'))
})
