import { fireEvent, screen, waitFor } from '@testing-library/react'
import { beforeEach, expect, test, vi } from 'vitest'

import {
  aPage,
  aSession,
  aVehicle,
  failure,
  fakeApi,
  noContent,
  ok,
  unreachable,
} from '../../test/fake-api'
import { renderApp } from '../../test/render-app'

const PHOTO_PAGE = '/coches/coche-1/foto'
const GET = 'GET /vehicles/coche-1'
const PUT = 'PUT /vehicles/coche-1/photo'
const DELETE = 'DELETE /vehicles/coche-1/photo'
const WITH_PHOTO = aVehicle({ photo_url: '/api/v1/vehicles/coche-1/photo?v=1' })
const REPLIES = {
  'GET /sessions/current': ok(aSession()),
  [GET]: ok(aVehicle()),
  [PUT]: ok(WITH_PHOTO),
}

// jsdom no abre ni dibuja imágenes. Que salga lo que tiene que salir se comprueba con Playwright.
const drawImage = vi.fn()
const close = vi.fn()
beforeEach(() => {
  drawImage.mockClear()
  close.mockClear()
  vi.stubGlobal('createImageBitmap', ({ name }: File) => {
    const [width, height] = name.split(/[x.]/).map(Number)
    return width ? Promise.resolve({ width, height, close }) : Promise.reject(new Error('no'))
  })
  const brush = { fillRect: vi.fn(), drawImage } as unknown as CanvasRenderingContext2D
  vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(brush as never)
  vi.spyOn(HTMLCanvasElement.prototype, 'toBlob').mockImplementation(function (
    this: HTMLCanvasElement,
    done,
    type,
  ) {
    done(new Blob([`${this.width}x${this.height}`], { type }))
  })
  URL.createObjectURL = () => 'blob:foto'
  URL.revokeObjectURL = () => undefined
})

/** El nombre dice lo que mide: `4000x3000.jpg`. */
const aPhoto = (name: string) => new File(['x'], name, { type: 'image/jpeg' })
const button = (name: string) => screen.getByRole('button', { name })
const choose = () => screen.findByLabelText<HTMLInputElement>('Elegir una foto')
const cropDrawn = () => drawImage.mock.lastCall?.slice(1, 5)

test('AC-008: una foto 4:3 no se encuadra, se ve cómo queda y se envía reducida', async () => {
  const api = fakeApi(REPLIES)
  const { user, path } = renderApp(PHOTO_PAGE)
  await user.upload(await choose(), aPhoto('4000x3000.jpg'))
  const preview = await screen.findByRole('region', { name: 'Así queda' })
  expect(document.activeElement).toBe(preview)
  expect(screen.getByText('Ibiza rojo')).toBeTruthy()
  await waitFor(() => expect(preview.querySelector('img')?.src).toBe('blob:foto'))
  expect(api.sent.some(({ route }) => route === PUT)).toBe(false)

  api.reply(GET, ok(WITH_PHOTO))
  await user.click(button('Guardar'))
  await waitFor(() => expect(path()).toBe('/coches/coche-1'))
  const sent = api.sent.find(({ route }) => route === PUT)?.body as Blob
  expect(sent.type).toBe('image/jpeg')
  expect(await sent.text()).toBe('1200x900')
  await waitFor(() =>
    expect(document.querySelector('main img')?.getAttribute('src')).toBe(WITH_PHOTO.photo_url),
  )
  expect(close).toHaveBeenCalledOnce()
})

test('AC-114: una foto pequeña no se amplía', async () => {
  const api = fakeApi(REPLIES)
  const { user } = renderApp(PHOTO_PAGE)
  await user.upload(await choose(), aPhoto('643x482.jpg'))
  await user.click(await screen.findByRole('button', { name: 'Guardar' }))
  await waitFor(() => expect(api.sent.some(({ route }) => route === PUT)).toBe(true))
  const sent = api.sent.find(({ route }) => route === PUT)?.body as Blob
  expect(await sent.text()).toBe('640x480')
})

test('AC-009: una en vertical se encuadra, también solo con el teclado', async () => {
  fakeApi(REPLIES)
  const { user } = renderApp(PHOTO_PAGE)
  await user.upload(await choose(), aPhoto('3000x4000.jpg'))
  const framing = await screen.findByRole('region', { name: 'Encuadra el coche' })
  expect(document.activeElement).toBe(framing)
  await user.tab()
  expect(document.activeElement).toBe(screen.getByRole('application'))
  await user.keyboard('{ArrowUp}{ArrowLeft}')
  // `false`: la flecha no desplaza además la página.
  expect(fireEvent.keyDown(screen.getByRole('application'), { key: 'ArrowUp' })).toBe(false)
  fireEvent.change(screen.getByRole('slider', { name: 'Ampliar' }), { target: { value: '2' } })
  await user.click(button('Recortar'))
  await screen.findByRole('region', { name: 'Así queda' })
  // 875 del centro, más dos pasos de 60, más lo que se quita arriba al ampliar.
  expect(cropDrawn()).toEqual([750, 875 + 120 + 562.5, 1500, 1125])

  await user.click(button('Encuadrar'))
  await user.click(await screen.findByRole('button', { name: 'Recortar' }))
  expect(cropDrawn()).toEqual([750, 875 + 120 + 562.5, 1500, 1125])
})

test('«Otra foto» vuelve a donde salió la primera, y empieza de nuevo', async () => {
  fakeApi(REPLIES)
  const { user } = renderApp(PHOTO_PAGE)
  expect((await choose()).hasAttribute('capture')).toBe(false)
  await user.upload(screen.getByLabelText('Hacer una foto'), aPhoto('3000x4000.jpg'))
  await user.click(await screen.findByRole('application'))
  await user.keyboard('{ArrowUp}')
  const another = screen.getByLabelText('Otra foto')
  expect(another.getAttribute('capture')).toBe('environment')
  await user.upload(another, aPhoto('3000x4000.jpg'))
  await waitFor(() => expect(close).toHaveBeenCalledOnce())
  await user.click(button('Recortar'))
  await screen.findByRole('region', { name: 'Así queda' })
  expect(cropDrawn()).toEqual([0, 875, 3000, 2250])
})

test('AC-207: si no se puede abrir, lo dice y se puede elegir otra', async () => {
  const api = fakeApi(REPLIES)
  const { user } = renderApp(PHOTO_PAGE)
  await user.upload(await choose(), aPhoto('rota.jpg'))
  expect((await screen.findByRole('alert')).textContent).toBe(
    'Este navegador no puede abrir esa foto. Prueba con una JPG',
  )
  // Vacío: si no, elegir otra vez la misma no haría nada.
  expect((await choose()).files).toHaveLength(0)
  await user.upload(await choose(), aPhoto('4000x3000.jpg'))
  await screen.findByRole('region', { name: 'Así queda' })
  expect(screen.queryByRole('alert')).toBeNull()

  // Con una ya elegida, la que falla no la cambia.
  await user.upload(screen.getByLabelText('Otra foto'), aPhoto('rota.jpg'))
  await screen.findByRole('alert')
  expect(button('Guardar')).toBeTruthy()
  expect(api.sent.some(({ route }) => route === PUT)).toBe(false)
})

test('AC-113 y AC-203: si no se puede guardar, la foto sigue ahí y se puede repetir', async () => {
  const api = fakeApi({ ...REPLIES, [PUT]: unreachable })
  const { user, path } = renderApp(PHOTO_PAGE)
  await user.upload(await choose(), aPhoto('4000x3000.jpg'))
  await user.click(await screen.findByRole('button', { name: 'Guardar' }))
  expect((await screen.findByRole('alert')).textContent).toContain('No hay conexión')
  api.reply(PUT, ok(WITH_PHOTO))
  await user.click(button('Guardar'))
  await waitFor(() => expect(path()).toBe('/coches/coche-1'))
})

test('AC-110 y AC-113: solo pregunta antes de salir si hay una foto sin guardar', async () => {
  fakeApi({ ...REPLIES, 'GET /vehicles?limit=11': aPage([aVehicle()]) })
  const { user, path } = renderApp()
  await user.click(await screen.findByRole('link', { name: 'Poner foto' }))
  await choose()
  await user.click(button('Volver'))
  expect(path()).toBe('/')

  await user.click(await screen.findByRole('link', { name: 'Poner foto' }))
  await user.upload(await choose(), aPhoto('4000x3000.jpg'))
  await screen.findByRole('region', { name: 'Así queda' })
  await user.click(button('Volver'))
  await screen.findByRole('dialog', { name: '¿Salir sin guardar?' })
  await user.click(button('Seguir aquí'))
  expect(button('Guardar')).toBeTruthy()
  await user.click(button('Guardar'))
  await waitFor(() => expect(path()).toBe('/'))
})

test('AC-018: quitar la foto se pregunta antes, y dice que es para siempre', async () => {
  const api = fakeApi({ ...REPLIES, [GET]: ok(WITH_PHOTO), [DELETE]: unreachable })
  const { user } = renderApp('/coches/coche-1')
  await user.click(await screen.findByRole('button', { name: 'Más opciones' }))
  await user.click(button('Quitar foto'))
  expect(screen.getByRole('dialog', { name: '¿Quitar la foto?' }).textContent).toContain(
    'Se borra para siempre',
  )
  await user.click(button('Dejarla'))
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(api.sent.some(({ route }) => route === DELETE)).toBe(false)

  await user.click(button('Más opciones'))
  await user.click(button('Quitar foto'))
  await user.click(button('Quitar foto'))
  await screen.findByRole('alert')
  expect(document.querySelector('main img')).toBeTruthy()

  api.reply(DELETE, noContent())
  await user.click(button('Quitar foto'))
  const add = await screen.findByRole('link', { name: 'Poner foto' })
  expect(add.getAttribute('href')).toBe(PHOTO_PAGE)
  expect(screen.queryByRole('dialog')).toBeNull()
  await user.click(button('Más opciones'))
  expect(screen.queryByRole('button', { name: 'Quitar foto' })).toBeNull()
})

test('cambiar la foto avisa de que la de ahora se borra', async () => {
  fakeApi({ ...REPLIES, [GET]: ok(WITH_PHOTO) })
  const { user, path } = renderApp('/coches/coche-1')
  await user.click(await screen.findByRole('button', { name: 'Más opciones' }))
  await user.click(screen.getByRole('link', { name: 'Cambiar foto' }))
  await choose()
  expect(path()).toBe(PHOTO_PAGE)
  expect(screen.getByText('Al guardar la nueva, esta se borra para siempre.')).toBeTruthy()
})

test('AC-602: `loading` va antes que `src`: si no, Safari pide todas las fotos a la vez', async () => {
  fakeApi({ ...REPLIES, [GET]: ok(WITH_PHOTO) })
  renderApp('/coches/coche-1')
  await screen.findByRole('heading', { name: 'Ibiza rojo' })
  const names = document.querySelector('main img')?.getAttributeNames() ?? []
  expect(names.indexOf('loading')).toBeGreaterThanOrEqual(0)
  expect(names.indexOf('loading')).toBeLessThan(names.indexOf('src'))
})

test('AC-208: la foto de un coche que no existe lo dice y no deja elegir', async () => {
  fakeApi({ ...REPLIES, [GET]: failure(404, 'not_found', 'No se encontró el coche') })
  renderApp(PHOTO_PAGE)
  expect((await screen.findByRole('alert')).textContent).toContain('No se encontró el coche')
  expect(screen.queryByLabelText('Elegir una foto')).toBeNull()
})
