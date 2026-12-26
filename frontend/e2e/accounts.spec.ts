import { randomUUID } from 'node:crypto'

import type { Browser, Page } from '@playwright/test'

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

const OWN_PASSWORD = 'una frase larga inventada'

const newUsername = () => `prueba-${randomUUID().slice(0, 8)}`

async function openAs(page: Page, account: Account, path: string) {
  await page.goto(path)
  await signIn(page, account)
  await expect(page.getByLabel('Contraseña', { exact: true })).toHaveCount(0)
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

async function choosePassword(phone: Page, account: Account) {
  await phone.goto('/')
  await signIn(phone, account)
  await phone.getByLabel('Contraseña nueva').fill(OWN_PASSWORD)
  await phone.getByRole('button', { name: 'Cambiar la contraseña' }).click()
  await expect(phone.getByRole('heading', { name: account.workshop })).toBeVisible()
}

/** Lo que se lee en las opciones que no caben en su recuadro. */
function spilledChoices(page: Page): Promise<string[]> {
  return page.evaluate(() =>
    [...document.querySelectorAll('fieldset div')]
      .filter(({ scrollWidth, clientWidth }) => scrollWidth > clientWidth)
      .map((box) => box.textContent),
  )
}

const rowOf = (page: Page, username: string) =>
  page.getByRole('listitem').filter({ hasText: username })

test('AC-006, AC-102 y AC-402: añade una cuenta con el teclado, y quien la recibe entra', async ({
  page,
  browser,
  baseURL,
  account,
  own,
}) => {
  test.slow()
  await addVehicle(own, 'Ibiza rojo')
  const username = newUsername()
  await openAs(page, account, '/')
  await page.getByRole('button', { name: 'Menú' }).click()
  await page.getByRole('link', { name: 'Cuentas de tu taller' }).click()
  await expect(rowOf(page, account.username)).toContainText('Tú, responsable')
  await page.getByRole('link', { name: 'Añadir cuenta' }).click()
  await page.getByLabel('Usuario').focus()
  await page.keyboard.type(username)
  await page.keyboard.press('Enter')

  await expect(page.getByRole('status')).toBeFocused()
  await expect(page.getByRole('status')).toContainText(`${username} ya tiene cuenta en tu taller`)
  const password = await passwordIn(page)
  expect(page.url()).not.toContain(password)
  const kept = await page.evaluate(() => JSON.stringify([history.state, { ...localStorage }]))
  expect(kept).not.toContain(password)
  await page.getByRole('button', { name: 'Ver las cuentas' }).click()
  await expect(rowOf(page, username)).toContainText('Contraseña temporal sin cambiar')
  await expect(page.getByText(password)).toHaveCount(0)

  const phone = await anotherDevice(browser, baseURL)
  await choosePassword(phone, { username, password, workshop: account.workshop })
  await expect(phone.getByText('Ibiza rojo')).toBeVisible()
  await phone.getByRole('button', { name: 'Menú' }).click()
  await expect(phone.getByRole('link', { name: 'Papelera' })).toBeVisible()
  await expect(phone.getByRole('link', { name: 'Cuentas de tu taller' })).toHaveCount(0)
  await phone.context().close()
  await page.reload()
  await expect(rowOf(page, username)).toBeVisible()
  await expect(page.getByText('Contraseña temporal sin cambiar')).toHaveCount(0)
})

test('AC-007: añade otro responsable, que también lleva las cuentas', async ({
  page,
  browser,
  baseURL,
  account,
}) => {
  const username = newUsername()
  await openAs(page, account, '/cuentas/nueva')
  await page.getByLabel('Usuario').fill(username)
  await page.keyboard.press('Tab')
  await expect(page.getByRole('radio', { name: 'Usar el taller' })).toBeFocused()
  await page.keyboard.press('ArrowDown')
  await expect(page.getByRole('radio', { name: 'Ser responsable' })).toBeChecked()
  await page.getByRole('button', { name: 'Crear cuenta' }).click()
  const password = await passwordIn(page)

  const phone = await anotherDevice(browser, baseURL)
  await choosePassword(phone, { username, password, workshop: account.workshop })
  await phone.getByRole('button', { name: 'Menú' }).click()
  await phone.getByRole('link', { name: 'Cuentas de tu taller' }).click()
  await expect(rowOf(phone, username)).toContainText('Tú, responsable')
  await expect(rowOf(phone, account.username)).toContainText('Desactivar')
  await phone.context().close()
})

test('AC-008: desactiva una cuenta con la sesión abierta, y la reactiva', async ({
  page,
  browser,
  playwright,
  baseURL,
  account,
  own,
}) => {
  test.slow()
  const colleague = { ...(await addColleague(own, playwright, baseURL)), workshop: '' }
  const phone = await anotherDevice(browser, baseURL)
  await openAs(phone, colleague, '/')
  await expect(phone.getByRole('heading', { name: account.workshop })).toBeVisible()
  await openAs(page, account, '/cuentas')
  const row = rowOf(page, colleague.username)
  await row.getByRole('button', { name: 'Desactivar' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Desactivar' }).click()
  await expect(row.getByRole('status')).toBeFocused()
  await expect(row).toContainText('Ya no puede entrar')

  await phone.getByRole('link', { name: 'Explorar por categorías' }).click()
  const expired = phone.getByRole('dialog', { name: 'Tu sesión ha terminado' })
  await expired.getByLabel('Contraseña', { exact: true }).fill(colleague.password)
  await expired.getByRole('button', { name: 'Entrar' }).click()
  await expect(expired.getByRole('alert')).toContainText('incorrectos')

  await row.getByRole('button', { name: 'Reactivar' }).click()
  await expect(row.getByRole('status')).toContainText('Cuenta reactivada')
  await expired.getByRole('button', { name: 'Entrar' }).click()
  await expect(expired).toBeHidden()
  await phone.context().close()
})

test('restablece la contraseña de alguien de su taller', async ({
  page,
  browser,
  playwright,
  baseURL,
  account,
  own,
}) => {
  const colleague = { ...(await addColleague(own, playwright, baseURL)), workshop: '' }
  await openAs(page, account, '/cuentas')
  const row = rowOf(page, colleague.username)
  await row.getByRole('button', { name: 'Restablecer contraseña' }).click()
  await page.getByRole('button', { name: 'Restablecer', exact: true }).click()
  const done = page.getByRole('dialog', { name: 'Contraseña restablecida' })
  await expect(done).toBeVisible()
  const password = await passwordIn(page)
  await done.getByRole('button', { name: 'Cerrar' }).click()
  await expect(row).toContainText('Contraseña temporal sin cambiar')

  const phone = await anotherDevice(browser, baseURL)
  await phone.goto('/')
  await signIn(phone, colleague)
  await expect(phone.getByRole('alert')).toContainText('incorrectos')
  await signIn(phone, { ...colleague, password })
  await expect(phone.getByRole('heading', { name: 'Elige tu contraseña' })).toBeVisible()
  await phone.context().close()
})

test('AC-201 y AC-202: dice qué le pasa al nombre, sin decir de qué taller es', async ({
  page,
  account,
  newAccount,
}) => {
  await openAs(page, account, '/cuentas/nueva')
  await page.getByRole('radio', { name: 'Ser responsable' }).check()
  const username = page.getByLabel('Usuario')
  await username.fill('la peña')
  await page.getByRole('button', { name: 'Crear cuenta' }).click()
  await expect(username).toBeFocused()
  await expect(username).toHaveAccessibleDescription(/letras.*De 3 a 32 letras/)
  await username.fill(newAccount.username)
  await page.getByRole('button', { name: 'Crear cuenta' }).click()
  await expect(username).toHaveAccessibleDescription(/no está disponible/)
  await expect(username).toHaveValue(newAccount.username)
  await expect(page.getByRole('radio', { name: 'Ser responsable' })).toBeChecked()
  await expect(page.getByText(newAccount.workshop)).toHaveCount(0)
})

test('AC-301: a quien no lleva el taller no se le ofrece, y la API tampoco le deja', async ({
  page,
  playwright,
  baseURL,
  own,
}) => {
  const colleague = { ...(await addColleague(own, playwright, baseURL)), workshop: '' }
  await openAs(page, colleague, '/cuentas')
  await expect(page.getByRole('heading', { name: 'Esta página no existe' })).toBeVisible()
  const { username, password } = colleague
  const api = await playwright.request.newContext({ baseURL })
  await succeed(api.post('/api/v1/sessions', { data: { username, password } }))
  expect((await api.get('/api/v1/accounts')).status()).toBe(403)
  expect((await api.post('/api/v1/accounts', { data: { username: 'x' } })).status()).toBe(403)
  await api.dispose()
})

test('AC-106 y AC-401: con textos largos, pantalla pequeña, letra al doble y sin fallos', async ({
  page,
  account,
  own,
}) => {
  test.slow()
  const long = `prueba-${randomUUID().replaceAll('-', '')}`.slice(0, 32)
  await succeed(own.post('/api/v1/accounts', { data: { username: long, role: 'owner' } }))
  const enlarge = () => page.evaluate(() => (document.documentElement.style.fontSize = '200%'))
  const check = async () => {
    await expectAccessible(page)
    await enlarge()
    await expectNoSideScroll(page)
    expect(await spilledChoices(page), 'texto que se sale de su recuadro').toEqual([])
    await page.evaluate(() => (document.documentElement.style.fontSize = ''))
  }
  await page.setViewportSize({ width: 320, height: 640 })
  await openAs(page, account, '/cuentas')
  const row = rowOf(page, long)
  await expect(row).toBeVisible()
  await check()
  await row.getByRole('button', { name: 'Desactivar' }).click()
  await check()
  await page.getByRole('dialog').getByRole('button', { name: 'Desactivar' }).click()
  await expect(row.getByRole('status')).toBeVisible()
  await check()
  await page.getByRole('link', { name: 'Añadir cuenta' }).click()
  await page.getByLabel('Usuario').fill(long)
  await page.getByRole('radio', { name: 'Ser responsable' }).check()
  await page.getByRole('button', { name: 'Crear cuenta' }).click()
  await expect(page.getByLabel('Usuario')).toHaveAccessibleDescription(/no está disponible/)
  await check()
  await page.getByLabel('Usuario').fill(newUsername())
  await page.getByRole('button', { name: 'Crear cuenta' }).click()
  await expect(page.getByRole('region', { name: 'Invitación' })).toBeVisible()
  await check()
})
