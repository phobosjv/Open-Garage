import { screen, waitFor, within } from '@testing-library/react'
import { expect, test } from 'vitest'

import {
  aPage,
  aSession,
  aVehicle,
  failure,
  fakeApi,
  HOME_VEHICLES,
  ok,
  unreachable,
} from '../../test/fake-api'
import { renderApp } from '../../test/render-app'

const CURRENT = { 'GET /sessions/current': ok(aSession()) }
const LIST = 'GET /vehicles?archived=false&limit=24&offset=0'
const NEXT = 'GET /vehicles?archived=false&limit=24&offset=2'
const GET = 'GET /vehicles/coche-1'
const CHANGE = 'PATCH /vehicles/coche-1'

const CAR = '/coches/coche-1'
const button = (name: string) => screen.getByRole('button', { name })
const two = [aVehicle(), aVehicle({ id: 'coche-2', alias: 'La Vespa' })]

test('AC-004: el inicio enseña los coches, y «Todos» si hay alguno', async () => {
  const photo_url = '/api/v1/vehicles/coche-2/photo?v=1'
  fakeApi({ ...CURRENT, [HOME_VEHICLES]: aPage([two[0], { ...two[1], photo_url }]) })
  renderApp()
  const first = await screen.findByRole('link', { name: /Ibiza rojo/ })
  expect(first.getAttribute('href')).toBe('/coches/coche-1')
  expect(screen.getByRole('link', { name: 'Poner foto' }).getAttribute('href')).toBe(`${CAR}/foto`)
  const photo = screen.getByRole('link', { name: /La Vespa/ }).querySelector('img')
  expect(photo?.getAttribute('src')).toBe(photo_url)
  expect(photo?.getAttribute('loading')).toBe('lazy')
  expect(screen.getByRole('link', { name: 'Todos' }).getAttribute('href')).toBe('/coches')
})

test('AC-004: sin coches, solo ofrece añadir uno', async () => {
  fakeApi(CURRENT)
  renderApp()
  const add = await screen.findByRole('link', { name: 'Añadir coche' })
  expect(add.getAttribute('href')).toBe('/coches/nuevo')
  expect(screen.queryByRole('link', { name: 'Todos' })).toBeNull()
})

test('AC-101: «Ver más» añade los siguientes sin repetir, y el teclado va al primero nuevo', async () => {
  const third = aVehicle({ id: 'coche-3', alias: 'El 205' })
  fakeApi({ ...CURRENT, [LIST]: aPage(two, 3), [NEXT]: aPage([two[1], third], 3) })
  const { user } = renderApp('/coches')
  await user.click(await screen.findByRole('button', { name: 'Ver más' }))
  await waitFor(() =>
    expect(within(screen.getByRole('list')).getAllByRole('listitem')).toHaveLength(3),
  )
  expect(document.activeElement).toBe(screen.getByRole('link', { name: /El 205/ }))
  expect(screen.queryByRole('button', { name: 'Ver más' })).toBeNull()
})

test('si «Ver más» falla, lo dice y lo que había sigue ahí', async () => {
  fakeApi({ ...CURRENT, [LIST]: aPage(two, 3), [NEXT]: unreachable })
  const { user } = renderApp('/coches')
  await user.click(await screen.findByRole('button', { name: 'Ver más' }))
  expect((await screen.findByRole('alert')).textContent).toContain('No hay conexión')
  expect(screen.getByRole('link', { name: /La Vespa/ })).toBeTruthy()
  expect(button('Ver más')).toBeTruthy()
})

test('la ficha enseña lo que se sabe, y nada de lo que no', async () => {
  fakeApi({ ...CURRENT, [GET]: ok(aVehicle({ mileage_km: 214000, plate: '0000BBB' })) })
  renderApp('/coches/coche-1')
  await screen.findByRole('heading', { name: 'Ibiza rojo' })
  expect(document.title).toBe('Coche - Open Garage')
  expect(screen.getByText('214.000')).toBeTruthy()
  expect(screen.getByText('0000BBB')).toBeTruthy()
  expect(screen.queryByText('VIN')).toBeNull()
})

test('AC-007: archivar se puede deshacer', async () => {
  const api = fakeApi({
    ...CURRENT,
    [GET]: ok(aVehicle()),
    [CHANGE]: ok(aVehicle({ is_archived: true })),
  })
  const { user } = renderApp('/coches/coche-1')
  await user.click(await screen.findByRole('button', { name: 'Más opciones' }))
  await user.click(button('Archivar'))
  await screen.findByText(/Coche archivado/)
  expect(api.sent.at(-1)).toEqual({ route: CHANGE, body: { is_archived: true } })

  api.reply(CHANGE, ok(aVehicle()))
  await user.click(button('Deshacer'))
  const notice = await screen.findByText(/vuelve a estar con los demás/)
  expect(api.sent.at(-1)?.body).toEqual({ is_archived: false })
  expect(document.activeElement).toBe(notice.parentElement)
})

test('AC-007: uno que ya estaba archivado lo dice y se puede recuperar', async () => {
  const api = fakeApi({ ...CURRENT, [GET]: ok(aVehicle({ is_archived: true })) })
  const { user } = renderApp('/coches/coche-1')
  await screen.findByText('Este coche está archivado.')
  api.reply(CHANGE, unreachable)
  await user.click(button('Recuperar'))
  await screen.findByRole('alert')
  expect(screen.getByText('Este coche está archivado.')).toBeTruthy()
  api.reply(CHANGE, ok(aVehicle()))
  await user.click(button('Recuperar'))
  await screen.findByText(/vuelve a estar con los demás/)
})

test('AC-208: un coche que no existe lo dice y ofrece ir al inicio', async () => {
  const missing = failure(404, 'not_found', 'No se encontró el coche')
  fakeApi({ ...CURRENT, [GET]: missing })
  const { user, path } = renderApp('/coches/coche-1')
  expect((await screen.findByRole('alert')).textContent).toContain('No se encontró el coche')
  await user.click(screen.getByRole('link', { name: 'Ir al inicio' }))
  expect(path()).toBe('/')
})

test('AC-203: si la ficha no llega, se puede repetir', async () => {
  const api = fakeApi({ ...CURRENT, [GET]: unreachable })
  const { user } = renderApp('/coches/coche-1')
  await screen.findByRole('alert')
  api.reply(GET, ok(aVehicle()))
  await user.click(button('Volver a intentarlo'))
  await screen.findByRole('heading', { name: 'Ibiza rojo' })
})

test('AC-205: si la sesión termina al abrir una pantalla, al entrar llegan sus datos', async () => {
  const api = fakeApi({
    ...CURRENT,
    [GET]: failure(401, 'unauthenticated'),
    'POST /sessions': ok(aSession()),
  })
  const { user } = renderApp('/coches/coche-1')
  await screen.findByRole('dialog', { name: 'Tu sesión ha terminado' })
  expect(screen.queryByRole('alert')).toBeNull()
  api.reply(GET, ok(aVehicle()))
  await user.type(screen.getByLabelText('Contraseña'), 'una frase larga inventada')
  await user.click(button('Entrar'))
  await screen.findByRole('heading', { name: 'Ibiza rojo' })
})

test('AC-304: un alias que parece código se lee tal cual', async () => {
  const alias = '<img src=x onerror=alert(1)>'
  fakeApi({ ...CURRENT, [GET]: ok(aVehicle({ alias, notes: '<b>nota</b>' })) })
  renderApp('/coches/coche-1')
  await screen.findByRole('heading', { name: alias })
  expect(screen.getByText('<b>nota</b>')).toBeTruthy()
  expect(document.querySelector('main img, main b')).toBeNull()
})
