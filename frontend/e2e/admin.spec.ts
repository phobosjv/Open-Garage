import { randomUUID } from 'node:crypto'

import type { APIRequestContext, Browser, Page } from '@playwright/test'

import {
  addColleague,
  addVehicle,
  expect,
  expectAccessible,
  expectNoSideScroll,
  signIn,
  succeed,
  test,
  type Account,
} from './support'

/** Quien administra la instalación de prueba. Que no lo sea nadie lo comprueba `support.ts`. */
const ADMIN: Account = {
  username: process.env.E2E_USERNAME ?? '',
  password: process.env.E2E_PASSWORD ?? '',
  workshop: '',
}
const OWN_PASSWORD = 'una frase larga inventada'

/** Empieza por «AA» para salir entre los primeros de la lista, que crece con cada prueba. */
const newNames = () => {
  const mark = randomUUID().slice(0, 8)
  return { name: `AA ${mark}`, owner: `prueba-${mark}` }
}

async function openAsAdmin(page: Page, path: string) {
  await page.goto(path)
  await signIn(page, ADMIN)
  await expect(page.getByLabel('Usuario', { exact: true })).toHaveCount(0)
}

/** La contraseña que lleva la invitación que se está viendo. */
async function passwordIn(page: Page): Promise<string> {
  const text = await page.getByRole('region', { name: 'Invitación' }).textContent()
  return /Contraseña temporal: ((?:[a-z0-9]{4}-){3}[a-z0-9]{4})/.exec(text!)![1]!
}

/** Otra persona, en su propio dispositivo. */
async function anotherDevice(browser: Browser, baseURL: string | undefined): Promise<Page> {
  return (await browser.newContext({ baseURL })).newPage()
}

async function createWorkshop(admin: APIRequestContext, name: string, owner_username: string) {
  const created = await succeed(admin.post('/api/v1/workshops', { data: { name, owner_username } }))
  return (await created.json()) as { workshop: { id: string }; temporary_password: string }
}

test('AC-001, AC-102 y AC-402: crea un taller con el teclado, y su responsable entra', async ({
  page,
  browser,
  baseURL,
}) => {
  const { name, owner } = newNames()
  await openAsAdmin(page, '/')
  await page.getByRole('button', { name: 'Menú' }).click()
  await page.getByRole('link', { name: 'Administración' }).click()
  await page.getByRole('link', { name: 'Talleres' }).click()
  await page.getByRole('link', { name: 'Crear taller' }).click()
  await page.getByLabel('Nombre del taller').focus()
  await page.keyboard.type(name)
  await page.keyboard.press('Tab')
  await page.keyboard.type(owner)
  await page.keyboard.press('Enter')

  await expect(page.getByRole('status')).toBeFocused()
  await expect(page.getByRole('status')).toContainText(`«${name}» ya está creado`)
  const password = await passwordIn(page)
  expect(page.url()).not.toContain(password)
  const kept = await page.evaluate(() => JSON.stringify([history.state, { ...localStorage }]))
  expect(kept).not.toContain(password)

  await page.reload()
  await expect(page.getByLabel('Nombre del taller')).toHaveValue('')
  await expect(page.getByText(password)).toHaveCount(0)
  await page.getByRole('button', { name: 'Volver' }).click()
  await expect(page.getByRole('link', { name })).toBeVisible()

  const phone = await anotherDevice(browser, baseURL)
  await phone.goto('/')
  await signIn(phone, { username: owner, password, workshop: name })
  await phone.getByLabel('Contraseña nueva').fill(OWN_PASSWORD)
  await phone.getByRole('button', { name: 'Cambiar la contraseña' }).click()
  await expect(phone.getByRole('heading', { name })).toBeVisible()
  await expect(phone.getByRole('link', { name: 'Añadir coche' })).toBeVisible()
  await phone.context().close()
})

test('AC-002: el texto copiado es el que se ve', async ({ page, browserName }) => {
  test.skip(browserName !== 'chromium', 'Los demás no dejan leer lo copiado desde una prueba')
  await page.context().grantPermissions(['clipboard-read', 'clipboard-write'])
  const { name, owner } = newNames()
  await openAsAdmin(page, '/administracion/talleres/nuevo')
  await page.getByLabel('Nombre del taller').fill(name)
  await page.getByLabel('Usuario de su responsable').fill(owner)
  await page.getByRole('button', { name: 'Crear taller' }).click()
  await page.getByRole('button', { name: 'Copiar' }).click()
  await expect(page.getByText('Copiado.')).toBeVisible()
  const copied = await page.evaluate(() => navigator.clipboard.readText())
  expect(copied.split(/\r?\n/)).toEqual([
    'Open Garage',
    `Usuario: ${owner}`,
    `Contraseña temporal: ${await passwordIn(page)}`,
    expect.stringMatching(/^Vale hasta el \d{1,2} de \w+, a las \d\d:\d\d\. Al entrar/),
  ])
})

test('AC-003: le cambia el nombre, y su gente lo ve', async ({
  page,
  browser,
  baseURL,
  admin,
  account,
}) => {
  const phone = await anotherDevice(browser, baseURL)
  await phone.goto('/')
  await signIn(phone, account)
  await expect(phone.getByRole('heading', { name: account.workshop })).toBeVisible()
  const id = await workshopIdOf(admin, account.workshop)
  await openAsAdmin(page, `/administracion/talleres/${id}`)

  const renamed = `${account.workshop} bis`
  await page.getByRole('button', { name: 'Más opciones' }).click()
  await page.getByRole('button', { name: 'Cambiar el nombre' }).click()
  await expect(page.getByLabel('Nombre del taller')).toBeFocused()
  await page.getByLabel('Nombre del taller').fill(renamed)
  await page.getByRole('button', { name: 'Guardar' }).click()
  await expect(page.getByRole('heading', { name: renamed })).toBeVisible()
  await phone.reload()
  await expect(phone.getByRole('heading', { name: renamed })).toBeVisible()
  await phone.context().close()
})

test('AC-004: lo desactiva con alguien dentro, y lo reactiva', async ({
  page,
  browser,
  baseURL,
  admin,
  account,
}) => {
  test.slow()
  const phone = await anotherDevice(browser, baseURL)
  await phone.goto('/')
  await signIn(phone, account)
  await expect(phone.getByRole('heading', { name: account.workshop })).toBeVisible()
  const id = await workshopIdOf(admin, account.workshop)
  await openAsAdmin(page, `/administracion/talleres/${id}`)
  await page.getByRole('button', { name: 'Más opciones' }).click()
  await page.getByRole('button', { name: 'Desactivar' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Desactivar' }).click()
  await expect(page.getByRole('status')).toBeFocused()
  await expect(page.getByRole('status')).toContainText('Taller desactivado')

  await phone.getByRole('link', { name: 'Explorar por categorías' }).click()
  const expired = phone.getByRole('dialog', { name: 'Tu sesión ha terminado' })
  await expired.getByLabel('Contraseña', { exact: true }).fill(account.password)
  await expired.getByRole('button', { name: 'Entrar' }).click()
  await expect(expired.getByRole('alert')).toContainText('incorrectos')

  await page.getByRole('button', { name: 'Reactivar' }).click()
  await expect(page.getByText('vuelve a estar activo')).toBeVisible()
  await expired.getByRole('button', { name: 'Entrar' }).click()
  await expect(expired).toBeHidden()
  await phone.context().close()
})

/** La lista va por nombre, y los de las pruebas pueden no caber en una página. */
async function workshopIdOf(admin: APIRequestContext, name: string): Promise<string> {
  for (let offset = 0; ; offset += 100) {
    const found = await succeed(admin.get('/api/v1/workshops', { params: { limit: 100, offset } }))
    const { items } = (await found.json()) as { items: { id: string; name: string }[] }
    const one = items.find((workshop) => workshop.name === name)
    if (one) return one.id
    expect(items, `no está el taller ${name}`).not.toHaveLength(0)
  }
}

test('AC-005: restablece la contraseña de un responsable', async ({
  page,
  browser,
  baseURL,
  admin,
  account,
}) => {
  const id = await workshopIdOf(admin, account.workshop)
  await openAsAdmin(page, `/administracion/talleres/${id}`)
  await page.getByRole('button', { name: 'Restablecer contraseña' }).click()
  await page.getByRole('button', { name: 'Restablecer', exact: true }).click()
  const done = page.getByRole('dialog', { name: 'Contraseña restablecida' })
  await expect(done).toBeVisible()
  const password = await passwordIn(page)
  // Pulsar fuera sin querer no la pierde.
  await page.mouse.click(4, 4)
  await expect(done).toBeVisible()
  await done.getByRole('button', { name: 'Cerrar' }).click()
  await expect(page.getByText('Contraseña temporal sin cambiar')).toBeVisible()
  await expect(page.getByText(password)).toHaveCount(0)

  const phone = await anotherDevice(browser, baseURL)
  await phone.goto('/')
  await signIn(phone, account)
  await expect(phone.getByRole('alert')).toContainText('incorrectos')
  await signIn(phone, { ...account, password })
  await expect(phone.getByRole('heading', { name: 'Elige tu contraseña' })).toBeVisible()
  await phone.context().close()
})

test('AC-302: el administrador no ve lo que guarda un taller', async ({
  page,
  playwright,
  baseURL,
  admin,
  account,
  own,
}) => {
  await addVehicle(own, 'Ibiza rojo')
  await succeed(own.post('/api/v1/customers', { data: { name: 'Clienta inventada' } }))
  const colleague = await addColleague(own, playwright, baseURL)
  const id = await workshopIdOf(admin, account.workshop)
  await openAsAdmin(page, '/administracion')
  const asked: string[] = []
  page.on('request', (request) => {
    const { pathname } = new URL(request.url())
    if (pathname.startsWith('/api/')) asked.push(pathname.replace(id, ':id'))
  })
  await page.goto(`/administracion/talleres/${id}`)
  await expect(page.getByText(account.username)).toBeVisible()
  await expect(page.getByText(colleague.username)).toHaveCount(0)
  await expect(page.getByText(/Ibiza|Clienta/)).toHaveCount(0)
  await page.waitForLoadState('networkidle')
  expect(asked).toEqual([
    // El nombre y el logo, que la web pide al abrirse: son de toda la instalación (IDN-R018).
    '/api/v1/installation',
    '/api/v1/sessions/current',
    '/api/v1/workshops/:id',
    '/api/v1/workshops/:id/owners',
  ])
})

test('AC-301: a un responsable no se le ofrece, y la API tampoco le deja', async ({
  page,
  account,
  own,
}) => {
  await page.goto('/administracion/talleres')
  await signIn(page, account)
  await expect(page.getByRole('heading', { name: 'Esta página no existe' })).toBeVisible()
  await page.getByRole('link', { name: 'Ir al inicio' }).click()
  await page.getByRole('button', { name: 'Menú' }).click()
  await expect(page.getByRole('link', { name: 'Papelera' })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Administración' })).toHaveCount(0)
  for (const path of ['', '/x', '/x/owners']) {
    expect((await own.get(`/api/v1/workshops${path}`)).status()).toBe(403)
  }
})

test('AC-106 y AC-401: con textos largos, pantalla pequeña, letra al doble y sin fallos', async ({
  page,
  admin,
}) => {
  test.slow()
  const name = `AA ${randomUUID()}`.padEnd(80, 'M')
  const owner = `prueba-${randomUUID().replaceAll('-', '')}`.slice(0, 32)
  const { workshop } = await createWorkshop(admin, name, owner)
  const enlarge = () => page.evaluate(() => (document.documentElement.style.fontSize = '200%'))
  const check = async () => {
    await expectAccessible(page)
    await enlarge()
    await expectNoSideScroll(page)
    await page.evaluate(() => (document.documentElement.style.fontSize = ''))
  }
  await page.setViewportSize({ width: 320, height: 640 })
  await openAsAdmin(page, '/administracion')
  await expect(page.getByRole('link', { name: 'Talleres' })).toBeVisible()
  await check()
  await page.getByRole('link', { name: 'Talleres' }).click()
  await expect(page.getByRole('link', { name })).toBeVisible()
  await check()
  await page.goto(`/administracion/talleres/${workshop.id}`)
  await expect(page.getByText(owner)).toBeVisible()
  await check()
  await page.getByRole('button', { name: 'Más opciones' }).click()
  await page.getByRole('button', { name: 'Desactivar' }).click()
  await check()
  await page.getByRole('button', { name: 'Dejarlo activo' }).click()
  await page.getByRole('button', { name: 'Restablecer contraseña' }).click()
  await check()
  await page.getByRole('button', { name: 'Restablecer', exact: true }).click()
  await expect(page.getByRole('region', { name: 'Invitación' })).toBeVisible()
  await check()
})

test('AC-401: crear un taller, también con un fallo a la vista', async ({ page, admin }) => {
  const { name, owner } = newNames()
  await createWorkshop(admin, name, owner)
  await openAsAdmin(page, '/administracion/talleres/nuevo')
  await page.getByLabel('Nombre del taller').fill(name)
  await page.getByLabel('Usuario de su responsable').fill('peña')
  await page.getByRole('button', { name: 'Crear taller' }).click()
  await expect(page.getByLabel('Usuario de su responsable')).toBeFocused()
  await page.getByLabel('Usuario de su responsable').fill(`${owner}-bis`)
  await page.getByRole('button', { name: 'Crear taller' }).click()
  await expect(page.getByLabel('Nombre del taller')).toBeFocused()
  await expect(page.getByLabel('Usuario de su responsable')).toHaveValue(`${owner}-bis`)
  await expectAccessible(page)
  await page.getByLabel('Nombre del taller').fill(`${name} bis`)
  await page.getByRole('button', { name: 'Crear taller' }).click()
  await expect(page.getByRole('region', { name: 'Invitación' })).toBeVisible()
  await expectAccessible(page)
})

test('AC-009: el manual de administración se abre en otra pestaña', async ({ page }) => {
  await openAsAdmin(page, '/administracion')
  const opened = page.context().waitForEvent('response', (r) => r.url().endsWith('.pdf'))
  await page.getByRole('link', { name: 'Manual de administración' }).click()
  const response = await opened
  expect(response.headers()['content-type']).toBe('application/pdf')
  await expect(page.getByRole('heading', { name: 'Administración' })).toBeVisible()

  const manual = await page.request.get(response.url())
  expect((await manual.body()).subarray(0, 5).toString()).toBe('%PDF-')
})
