import { randomUUID } from 'node:crypto'

import type { APIRequestContext, Page } from '@playwright/test'

import { addDocument, aNewPdf } from './documents'
import { button } from './pdfs'
import {
  expect,
  expectAccessible,
  expectNoSideScroll,
  findModel,
  signIn,
  succeed,
  test,
  type Account,
} from './support'

const heading = (page: Page, name: string) => page.getByRole('heading', { name, exact: true })
const link = (page: Page, name: string) => page.getByRole('link', { name, exact: true })
const documents = (page: Page) => page.locator('section').getByRole('listitem')
const choose = (page: Page, whose: string) => page.getByText(whose, { exact: true }).click()

async function open(page: Page, account: Account, path: string) {
  await page.goto(path)
  await signIn(page, account)
}

test('AC-027: se explora desde el inicio, y cada número suma lo que cuelga', async ({
  page,
  account,
  own,
}) => {
  test.slow()
  await addDocument(own, { title: 'Latiguillos', category: 'Frenos' })
  const { id } = await addDocument(own, { title: 'Pastillas', category: 'Discos y pastillas' })
  await open(page, account, '/')
  await expectAccessible(page)
  await link(page, 'Explorar por categorías').click()
  await expect(heading(page, 'Explorar')).toBeFocused()
  await choose(page, 'De tu taller')
  await expect(link(page, 'Frenos 2 documentos')).toBeVisible()
  await expect(link(page, 'Motor 0 documentos')).toBeVisible()
  await expect(page.getByRole('list', { name: 'Categorías' }).getByRole('listitem')).toHaveCount(10)
  await expectAccessible(page)

  await link(page, 'Frenos 2 documentos').click()
  await expect(heading(page, 'Frenos')).toBeFocused()
  await expect(page).toHaveURL(/\/explorar\/[\w-]+$/)
  await expect(heading(page, '2 documentos')).toBeVisible()
  await expect(documents(page)).toHaveText([/^Pastillas/, /^Latiguillos/])
  await expectAccessible(page)

  await link(page, 'Discos y pastillas 1 documento').click()
  await expect(heading(page, '1 documento')).toBeVisible()
  await expect(documents(page)).toHaveText([/^Pastillas/])
  // Lo que se envía a la papelera deja de contar (AC-025).
  await link(page, 'Pastillas Manual, en Discos y pastillas').click()
  await expect(heading(page, 'Pastillas')).toBeVisible()
  await succeed(own.patch(`/api/v1/documents/${id}`, { data: { is_trashed: true } }))
  await button(page, 'Volver').click()
  await expect(page.getByText('Tu taller aún no tiene ninguno')).toBeVisible()
  await page.getByRole('navigation').getByRole('link', { name: 'Frenos' }).click()
  await expect(link(page, 'Discos y pastillas 0 documentos')).toBeVisible()
  await expect(documents(page)).toHaveText([/^Latiguillos/])
})

/** Uno del taller y dos de otro, que solo comparte uno. */
async function addAirbags(own: APIRequestContext, neighbour: APIRequestContext) {
  const [category, mark] = ['Airbag y cinturones', randomUUID().slice(0, 6)]
  const [mine, theirs, hidden] = [`Pretensores ${mark}`, `Airbag ${mark}`, `Privado ${mark}`]
  await addDocument(own, { title: mine, category })
  await addDocument(neighbour, { title: hidden, category })
  // Lo ven también las demás pruebas: es de un tipo y de un modelo que ninguna busca.
  const models = [(await findModel(neighbour, 'renault 5')).id]
  const { id } = await addDocument(neighbour, { title: theirs, kind: 'parts', category, models })
  await succeed(neighbour.put(`/api/v1/documents/${id}/sharing`))
  return { mine, theirs, hidden }
}

async function stopSharing(own: APIRequestContext) {
  const shared = await own.get('/api/v1/documents', { params: { own: true, shared: true } })
  const { items } = (await shared.json()) as { items: { id: string }[] }
  for (const { id } of items) await own.delete(`/api/v1/documents/${id}/sharing`)
}

test.describe('con algo compartido', () => {
  // Aunque algo falle, no queda nada compartido.
  test.afterEach(({ neighbour }) => stopSharing(neighbour))

  test('«De quién» separa lo del taller de lo compartido, también con el teclado', async ({
    page,
    account,
    own,
    neighbour,
  }) => {
    const { mine, theirs, hidden } = await addAirbags(own, neighbour)
    const seen = (title: string) => documents(page).filter({ hasText: title })
    await open(page, account, '/explorar')
    await page.getByRole('link', { name: /^Carrocería y chasis/ }).click()
    await page.getByRole('link', { name: /^Airbag y cinturones/ }).click()
    await expect(seen(mine)).toBeVisible()
    await expect(seen(theirs)).toBeVisible()
    await expect(seen(hidden)).toHaveCount(0)

    await page.getByRole('radio', { name: 'Todos' }).focus()
    await page.keyboard.press('ArrowRight')
    await expect(heading(page, '1 documento')).toBeVisible()
    await expect(seen(mine)).toBeVisible()
    await page.keyboard.press('ArrowRight')
    await expect(page.getByRole('radio', { name: 'Compartidos' })).toBeFocused()
    await expect(seen(theirs)).toBeVisible()
    await expect(seen(mine)).toHaveCount(0)
    await expectAccessible(page)

    // Sigue elegido al recargar, y no va en la dirección.
    await page.reload()
    await expect(page.getByRole('radio', { name: 'Compartidos' })).toBeChecked()
    await expect(seen(theirs)).toBeVisible()
    await expect(seen(mine)).toHaveCount(0)
    expect(new URL(page.url()).search).toBe('')
  })
})

test('AC-126: en una vacía se ofrece subir uno, y al volver está', async ({ page, account }) => {
  await open(page, account, '/explorar')
  await link(page, 'Climatización 0 documentos').click()
  await expect(page.getByText('Aún no hay ninguno en esta categoría.')).toBeVisible()
  await expectAccessible(page)
  await link(page, 'Subir documento').click()
  await page.getByLabel('Elegir un fichero').setInputFiles(aNewPdf('compresor.pdf'))
  const chosen = page.getByLabel('De qué trata').locator('option:checked')
  await expect(chosen).toHaveText('Climatización')
  await page.getByLabel('Qué es').selectOption('Manual')
  await page.getByRole('checkbox', { name: 'Todos los coches' }).check()
  await button(page, 'Subir documento').click()
  await expect(heading(page, 'Compresor')).toBeVisible()
  await button(page, 'Volver').click()
  await expect(heading(page, '1 documento')).toBeVisible()
  await expect(documents(page)).toHaveText([/^Compresor/])
})

test('«Buscar aquí» busca solo en esa categoría', async ({ page, account, own }) => {
  await addDocument(own, { title: 'Horquilla telescópica', category: 'Horquilla' })
  await addDocument(own, { title: 'Horquilla del embrague', category: 'Embrague' })
  await open(page, account, '/explorar')
  await link(page, 'Suspensión y dirección 1 documento').click()
  await button(page, 'Buscar aquí').click()
  await expect(page.getByText('Solo: Suspensión y dirección')).toBeVisible()
  await page.getByRole('searchbox').fill('horquilla')
  await page.getByRole('searchbox').press('Enter')
  await expect(page.getByRole('link', { name: /^Horquilla telescópica/ })).toBeVisible()
  await expect(page.getByRole('link', { name: /^Horquilla del embrague/ })).toHaveCount(0)
})

test('una larga se ve por partes, y cabe en una pantalla pequeña con la letra grande', async ({
  page,
  account,
  own,
}) => {
  for (let number = 1; number <= 21; number++) {
    await addDocument(own, { title: `Hoja ${number}`, category: 'Esquemas eléctricos' })
  }
  await page.setViewportSize({ width: 320, height: 640 })
  await open(page, account, '/explorar')
  await link(page, 'Sistema eléctrico y electrónica 21 documentos').click()
  await button(page, 'Ver más').click()
  await expect(documents(page)).toHaveCount(21)
  await expect(documents(page).last()).toBeFocused()
  await expect(documents(page).last()).toContainText('Hoja 1')
  await expect(button(page, 'Ver más')).toHaveCount(0)

  await page.evaluate(() => (document.documentElement.style.fontSize = '200%'))
  await expectNoSideScroll(page)
  await link(page, 'Esquemas eléctricos 21 documentos').click()
  await expect(heading(page, 'Esquemas eléctricos')).toBeInViewport()
  await expectNoSideScroll(page)
  await page.getByRole('navigation').getByRole('link', { name: 'Explorar' }).click()
  await expect(link(page, 'Sistema eléctrico y electrónica 21 documentos')).toBeVisible()
  await expectNoSideScroll(page)
})
