import { randomUUID } from 'node:crypto'

import type { Page } from '@playwright/test'

import { addLongModel, expect, expectAccessible, expectNoSideScroll, signIn, test } from './support'

const chooseModel = (page: Page) => page.getByRole('button', { name: /^Modelo/ })

async function openForm(page: Page, account: Parameters<typeof signIn>[1]) {
  await page.goto('/coches/nuevo')
  await signIn(page, account)
  await expect(page.getByLabel('Alias')).toBeVisible()
}

test('AC-005 y AC-402: añade un coche sin tocar el ratón', async ({ page, account }) => {
  await openForm(page, account)
  await page.getByLabel('Alias').focus()
  await page.keyboard.type('Ibiza rojo')
  await page.keyboard.press('Tab')
  await expect(chooseModel(page)).toBeFocused()
  await page.keyboard.press('Enter')

  const dialog = page.getByRole('dialog', { name: 'Elige el modelo' })
  await expect(dialog.getByLabel('Marca, modelo o motor')).toBeFocused()
  await page.keyboard.type('seat ibiza')
  await expect(dialog.getByRole('status')).toHaveText(/^\d+ modelos$/)
  const first = dialog.getByRole('listitem').first().getByRole('button')
  const name = await first.getByRole('strong').innerText()
  await page.keyboard.press('Tab')
  // Algún navegador se para antes en la propia lista, porque se puede desplazar.
  if (!(await first.evaluate((element) => element === document.activeElement))) {
    await page.keyboard.press('Tab')
  }
  await expect(first).toBeFocused()
  await page.keyboard.press('Enter')

  await expect(dialog).toBeHidden()
  await expect(chooseModel(page)).toBeFocused()
  await expect(chooseModel(page)).toContainText(name)
  await page.keyboard.press('Tab')
  await expect(page.getByLabel('Matrícula')).toBeFocused()
  await page.keyboard.press('Enter')
  await expect(page.getByRole('heading', { name: 'Ibiza rojo' })).toBeVisible()
  await expect(page.getByText(name)).toBeVisible()
  await page.getByRole('button', { name: 'Volver' }).click()
  await expect(page.getByLabel('Alias')).toHaveCount(0)
})

test('AC-006: crea un modelo sin salir, y si ya existe ofrece usarlo', async ({
  page,
  account,
}) => {
  test.slow()
  const model = `Modelo ${randomUUID().slice(0, 8)}`
  const form = page.getByRole('dialog', { name: 'Modelo nuevo' })
  const create = async (brand: string) => {
    await chooseModel(page).click()
    await page.getByRole('button', { name: 'No está: crear modelo' }).click()
    await form.getByLabel('Marca').fill(brand)
    await form.getByLabel('Modelo', { exact: true }).fill(model)
    await form.getByLabel('Primer año').fill('1999')
    await form.getByLabel('Combustible').selectOption('Diésel')
    await form.getByRole('button', { name: 'Crear modelo' }).click()
  }

  await openForm(page, account)
  await page.getByLabel('Alias').fill('Ibiza rojo')
  await create('seat')
  await expect(form.getByText('Indica el código de motor')).toHaveCount(2)
  await expect(form.getByLabel('Cilindrada')).toBeFocused()
  await expectAccessible(page)
  await form.getByLabel('Cilindrada').fill('1896')
  await form.getByLabel('Potencia').fill('90')
  await form.getByRole('button', { name: 'Crear modelo' }).click()
  await expect(chooseModel(page)).toContainText(`SEAT ${model}, desde 1999, 1.9 diésel, 90 CV`)
  await expect(page.getByLabel('Alias')).toHaveValue('Ibiza rojo')

  await create('Seat')
  await form.getByLabel('Cilindrada').fill('1896')
  await form.getByLabel('Potencia').fill('90')
  await form.getByRole('button', { name: 'Crear modelo' }).click()
  await expect(form.getByRole('alert')).toContainText('Ese modelo ya existe')
  await expectAccessible(page)
  await form.getByRole('button', { name: 'Usar ese modelo' }).click()
  await expect(form).toBeHidden()
  await expect(chooseModel(page)).toContainText(`SEAT ${model}`)
})

test('elegir modelo cabe en un móvil pequeño, y es accesible', async ({ page, account }) => {
  test.slow()
  await page.setViewportSize({ width: 320, height: 640 })
  await openForm(page, account)
  await chooseModel(page).click()
  await expectAccessible(page)
  await page.getByLabel('Marca, modelo o motor').fill('volkswagen golf')
  await page.getByRole('button', { name: 'Ver más' }).click()
  await expect(page.getByRole('dialog').getByRole('listitem').nth(20)).toBeVisible()
  await expectAccessible(page)
  await page.evaluate(() => (document.documentElement.style.fontSize = '200%'))
  await expectNoSideScroll(page)
  const create = page.getByRole('button', { name: 'No está: crear modelo' })
  await create.scrollIntoViewIfNeeded()
  await create.click()
  await expectNoSideScroll(page)
  await page.getByRole('dialog').getByLabel('Código de motor').scrollIntoViewIfNeeded()
  await expect(page.getByRole('dialog').getByLabel('Código de motor')).toBeInViewport()
})

test('AC-104: el aviso de que ya existe cabe con un nombre largo en un móvil pequeño', async ({
  page,
  account,
  own,
}) => {
  test.slow()
  const model = await addLongModel(own)
  const form = page.getByRole('dialog', { name: 'Modelo nuevo' })
  await page.setViewportSize({ width: 320, height: 640 })
  await openForm(page, account)
  await chooseModel(page).click()
  await page.getByRole('button', { name: 'No está: crear modelo' }).click()
  await form.getByLabel('Marca').fill(model.brand)
  await form.getByLabel('Modelo', { exact: true }).fill(model.name)
  await form.getByLabel('Primer año').fill(String(model.year_from))
  await form.getByLabel('Combustible').selectOption('Diésel')
  await form.getByLabel('Código de motor').fill(model.engine_code)
  await form.getByRole('button', { name: 'Crear modelo' }).click()
  const notice = form.getByRole('alert')
  await expect(notice).toContainText('Ese modelo ya existe')
  for (const size of ['100%', '200%']) {
    await page.evaluate((value) => (document.documentElement.style.fontSize = value), size)
    await expectNoSideScroll(page)
    // El diálogo se desplaza por dentro: la página no se ensancha, pero el aviso sí.
    const extra = await notice.evaluate((element) => element.scrollWidth - element.clientWidth)
    expect(extra, `lo que se sale del aviso con la letra al ${size}`).toBeLessThanOrEqual(1)
  }
})
