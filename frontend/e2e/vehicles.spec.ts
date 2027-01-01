import { randomUUID } from 'node:crypto'

import type { Page } from '@playwright/test'

import { addDocument } from './documents'
import {
  addLongModel,
  addVehicle,
  expect,
  expectAccessible,
  expectNoSideScroll,
  signIn,
  test,
} from './support'

const names = (page: Page) =>
  page.locator('main ul a').filter({ hasNotText: /Añadir coche|Poner foto/ })
const title = (page: Page, name: string) => page.getByRole('heading', { name })

async function openHome(page: Page, account: Parameters<typeof signIn>[1]) {
  await page.goto('/')
  await signIn(page, account)
  await expect(page.getByRole('link', { name: 'Añadir coche' })).toBeVisible()
}

test('AC-003: tras entrar se ve la ficha que se pedía, y «Volver» no sale de la web', async ({
  page,
  account,
  own,
}) => {
  const { id } = await addVehicle(own, 'Ibiza rojo')
  await page.goto(`/coches/${id}`)
  await signIn(page, account)
  await expect(title(page, 'Ibiza rojo')).toBeVisible()
  await expect(page).toHaveURL(`/coches/${id}`)
  await page.getByRole('button', { name: 'Volver' }).click()
  await expect(page).toHaveURL('/coches')
  await expect(names(page)).toHaveCount(1)
})

test('AC-004 y AC-101: el inicio enseña once, y la lista, todos', async ({
  page,
  account,
  own,
}) => {
  const aliases = Array.from({ length: 26 }, (_, i) => `Coche ${String(i + 1).padStart(2, '0')}`)
  await Promise.all(aliases.map((alias) => addVehicle(own, alias)))
  await openHome(page, account)
  await expect(names(page)).toHaveCount(11)
  await expect(names(page).first()).toContainText('Coche 01')
  await expect(names(page).last()).toContainText('Coche 11')

  await page.getByRole('link', { name: 'Todos' }).click()
  await expect(names(page)).toHaveCount(24)
  await page.getByRole('button', { name: 'Ver más' }).click()
  await expect(names(page)).toHaveCount(26)
  await expect(names(page).nth(24)).toBeFocused()
  for (const [index, alias] of aliases.entries()) {
    await expect(names(page).nth(index)).toContainText(alias)
  }
})

test('AC-007: corregir, archivar, deshacer y recuperar', async ({ page, account, own }) => {
  const { id } = await addVehicle(own, 'Ibiza rojo', { mileage_km: 214000 })
  await openHome(page, account)
  await names(page).click()
  await page.getByRole('button', { name: 'Más opciones' }).click()
  await page.getByRole('link', { name: 'Corregir datos' }).click()
  await page.getByLabel('Kilómetros').fill('215.300')
  await page.getByRole('button', { name: 'Guardar' }).click()
  await expect(page.getByText('215.300')).toBeVisible()
  await expect(page).toHaveURL(`/coches/${id}`)

  await page.getByRole('button', { name: 'Más opciones' }).click()
  await page.getByRole('button', { name: 'Archivar' }).click()
  await page.getByRole('button', { name: 'Deshacer' }).click()
  await expect(page.getByRole('status')).toHaveText(/vuelve a estar con los demás/)
  await expect(page.getByRole('status')).toBeFocused()

  await page.getByRole('button', { name: 'Más opciones' }).click()
  await page.getByRole('button', { name: 'Archivar' }).click()
  await expect(page.getByText('Coche archivado')).toBeVisible()
  await page.goto('/')
  await expect(page.getByRole('link', { name: 'Añadir coche' })).toBeVisible()
  await expect(names(page)).toHaveCount(0)
  await page.goto('/coches/archivados')
  await names(page).click()
  await page.getByRole('button', { name: 'Recuperar' }).click()
  await expect(page.getByRole('status')).toHaveText(/vuelve a estar con los demás/)
  await page.goto('/')
  await expect(names(page)).toHaveCount(1)
})

test('AC-110: pregunta antes de perder lo escrito, también al recargar', async ({
  page,
  account,
}) => {
  await openHome(page, account)
  await page.getByRole('link', { name: 'Añadir coche' }).click()
  await page.getByLabel('Alias').fill('Golf azul')

  await page.goBack()
  const question = page.getByRole('dialog', { name: '¿Salir sin guardar?' })
  await expect(question).toBeVisible()
  await expectAccessible(page)
  await question.getByRole('button', { name: 'Seguir aquí' }).click()
  await expect(page).toHaveURL('/coches/nuevo')
  await expect(page.getByLabel('Alias')).toHaveValue('Golf azul')

  const asked = page.waitForEvent('dialog')
  const reload = page.reload({ timeout: 5000 }).catch(() => null)
  await (await asked).dismiss()
  await reload
  await expect(page.getByLabel('Alias')).toHaveValue('Golf azul')

  await page.getByRole('button', { name: 'Volver' }).click()
  await question.getByRole('button', { name: 'Salir sin guardar' }).click()
  await expect(page).toHaveURL('/')
})

test('AC-205: si entra otra cuenta a mitad de un formulario, no ve nada de la anterior', async ({
  page,
  account,
  newAccount,
}) => {
  await openHome(page, account)
  await page.getByRole('link', { name: 'Añadir coche' }).click()
  await page.getByLabel('Alias').fill('Golf azul')
  await page.context().clearCookies()
  await page.getByRole('button', { name: /^Modelo/ }).click()
  await page.getByLabel('Marca, modelo o motor').fill('golf')
  const dialog = page.getByRole('dialog', { name: 'Tu sesión ha terminado' })
  await expect(dialog).toBeVisible()
  await dialog.getByLabel('Usuario').fill(newAccount.username)
  await dialog.getByLabel('Contraseña', { exact: true }).fill(newAccount.password)
  await dialog.getByRole('button', { name: 'Entrar' }).click()
  await expect(title(page, 'Elige tu contraseña')).toBeVisible()
  await expect(page.getByLabel('Alias')).toHaveCount(0)
})

test('AC-208: un coche inventado y uno de otro taller se ven igual', async ({
  page,
  account,
  admin,
}) => {
  const { id } = await addVehicle(admin, 'De otro taller')
  await openHome(page, account)
  for (const strange of [id, randomUUID()]) {
    for (const path of [`/coches/${strange}`, `/coches/${strange}/editar`]) {
      await page.goto(path)
      await expect(page.getByRole('alert')).toContainText('No se encontró el coche')
      await expect(page.getByRole('link', { name: 'Ir al inicio' })).toBeVisible()
      await expect(page.getByText('De otro taller')).toHaveCount(0)
    }
  }
  // Una dirección manipulada tampoco llega a otra parte de la API.
  await page.goto('/coches/..%2Faccounts')
  await expect(page.getByRole('alert')).toContainText('No se encontró')
})

test('AC-401 y AC-403: accesibilidad de las pantallas de los coches', async ({
  page,
  account,
  own,
}) => {
  test.slow()
  const data = { plate: '0000BBB', mileage_km: 214000, notes: 'Una nota\ncon dos líneas' }
  const { id } = await addVehicle(own, 'Ibiza rojo', data)
  await openHome(page, account)
  await expectAccessible(page)
  await page.goto('/coches')
  await expect(names(page)).toHaveCount(1)
  await expectAccessible(page)
  await page.goto(`/coches/${id}/editar`)
  await expect(page.getByLabel('Notas')).toHaveValue(data.notes)
  await expectAccessible(page)
  await page.goto(`/coches/${id}`)
  await page.getByRole('button', { name: 'Más opciones' }).click()
  await expectAccessible(page)
  await page.getByRole('button', { name: 'Archivar' }).click()
  await expect(page.getByText('Coche archivado')).toBeVisible()
  await expectAccessible(page)
})

test('AC-104: un alias largo cabe en un móvil pequeño y con la letra al doble', async ({
  page,
  account,
  own,
}) => {
  const alias = 'M'.repeat(60)
  const { id } = await addVehicle(own, alias, { color: 'W'.repeat(40), notes: 'W'.repeat(200) })
  await addVehicle(own, 'Corto')
  await page.setViewportSize({ width: 320, height: 640 })
  await openHome(page, account)
  for (const path of ['/', '/coches', `/coches/${id}`, `/coches/${id}/editar`]) {
    await page.goto(path)
    await expect(page.locator('main a, main h1, main input').first()).toBeVisible()
    await expectNoSideScroll(page)
    await page.evaluate(() => (document.documentElement.style.fontSize = '200%'))
    await expectNoSideScroll(page)
    const cut = await page.evaluate(() =>
      [...document.querySelectorAll('main span, main p, main dd')]
        .filter((element) => element.scrollWidth > element.clientWidth + 1 && element.clientWidth)
        .map((element) => element.className),
    )
    expect(cut, 'textos cortados').toEqual([])
  }
})

test('AC-104: el nombre largo de un modelo cabe en un móvil pequeño y con la letra al doble', async ({
  page,
  account,
  own,
}) => {
  const model = await addLongModel(own)
  const { id } = await addVehicle(own, 'Corto', { model_id: model.id })
  const manual = await addDocument(own, {
    title: 'Manual de taller',
    vehicles: [id],
    models: [model.id],
  })
  await page.setViewportSize({ width: 320, height: 640 })
  await openHome(page, account)
  const paths = [
    '/',
    '/coches',
    `/coches/${id}`,
    `/coches/${id}/editar`,
    `/documentos/${manual.id}`,
  ]
  for (const path of paths) {
    await page.goto(path)
    await expect(page.getByText(model.name).first()).toBeVisible()
    for (const size of ['100%', '200%']) {
      await page.evaluate((value) => (document.documentElement.style.fontSize = value), size)
      await expectNoSideScroll(page)
      expect(await cutTexts(page), `textos cortados en ${path} con la letra al ${size}`).toEqual([])
    }
  }
})

function cutTexts(page: Page): Promise<string[]> {
  return page.evaluate(() =>
    [...document.querySelectorAll('main span, main p, main dd')]
      .filter((element) => element.clientWidth > 0 && element.scrollWidth > element.clientWidth + 1)
      .map((element) => element.className || element.outerHTML.slice(0, 80)),
  )
}
