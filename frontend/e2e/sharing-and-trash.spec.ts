import { randomUUID } from 'node:crypto'

import type { APIRequestContext, Page } from '@playwright/test'

import { addDocument, aNewPdf, countNamed } from './documents'
import { button } from './pdfs'
import {
  addColleague,
  addVehicle,
  expect,
  expectAccessible,
  expectNoSideScroll,
  findModel,
  signIn,
  succeed,
  test,
  type Account,
} from './support'

const dialog = (page: Page) => page.getByRole('dialog')
const answer = (page: Page, name: string) =>
  dialog(page).getByRole('button', { name, exact: true }).click()
const datum = (page: Page, name: string) =>
  page.locator('main dl > div').filter({ hasText: name }).locator('dd')
const row = (page: Page, title: string) =>
  page.getByRole('listitem').filter({ has: page.getByRole('link', { name: title }) })
const statusOf = async (api: APIRequestContext, id: string) =>
  (await api.get(`/api/v1/documents/${id}`)).status()

async function open(page: Page, account: Omit<Account, 'workshop'>, path: string) {
  await page.goto(path)
  await signIn(page, { ...account, workshop: '' })
}

async function choose(page: Page, name: string) {
  await button(page, 'Más opciones').click()
  await answer(page, name)
}

/** Lo compartido lo ven también las demás pruebas: es de un modelo que ninguna busca. */
async function addToShare(own: APIRequestContext, title: string, more = {}) {
  const { id: model } = await findModel(own, 'renault 5')
  return (await addDocument(own, { title, models: [model], ...more })).id
}

async function trash(own: APIRequestContext, title: string) {
  const { id } = await addDocument(own, { title })
  await succeed(own.patch(`/api/v1/documents/${id}`, { data: { is_trashed: true } }))
  return id
}

// Aunque algo falle, no queda nada compartido.
test.afterEach(async ({ own }) => {
  const shared = await own.get('/api/v1/documents', { params: { own: true, shared: true } })
  const { items } = (await shared.json()) as { items: { id: string }[] }
  for (const { id } of items) await own.delete(`/api/v1/documents/${id}/sharing`)
})

test('AC-024: se comparte viendo antes qué verán, y se deja de compartir', async ({
  page,
  account,
  own,
  neighbour,
}) => {
  const id = await addToShare(own, 'Carburador', { description: 'Reglaje del ralentí' })
  await open(page, account, `/documentos/${id}`)
  await expect(datum(page, 'Quién lo ve')).toHaveText('Solo tu taller')
  await choose(page, 'Compartir')
  const seen = dialog(page).locator('dl')
  await expect(seen).toContainText('Carburador')
  await expect(seen).toContainText('Motor')
  await expect(seen).toContainText(/Renault 5/i)
  await expect(seen).toContainText('Reglaje del ralentí')
  await expect(dialog(page)).toContainText('no lleva matrículas ni datos de clientes')
  await expectAccessible(page)
  expect(await statusOf(neighbour, id)).toBe(404)

  await answer(page, 'Compartir')
  const notice = page.getByRole('status').filter({ hasText: 'Ahora lo ven todos los talleres.' })
  await expect(notice).toBeFocused()
  await expect(datum(page, 'Quién lo ve')).toHaveText('Todos los talleres')
  expect(await statusOf(neighbour, id)).toBe(200)

  await choose(page, 'Dejar de compartir')
  await expect(dialog(page)).toContainText('no se puede retirar')
  await expectAccessible(page)
  await answer(page, 'Dejar de compartir')
  await expect(page.getByText('Ya solo lo ve tu taller.')).toBeVisible()
  await expect(datum(page, 'Quién lo ve')).toHaveText('Solo tu taller')
  expect(await statusOf(neighbour, id)).toBe(404)
})

test('AC-025: va a la papelera sin preguntar, se deshace, y deja de encontrarse', async ({
  page,
  account,
  own,
}) => {
  const { id: vehicle } = await addVehicle(own, 'Ibiza rojo')
  const word = `Embrague${randomUUID().slice(0, 6)}`
  await addDocument(own, { title: word, vehicles: [vehicle] })
  await open(page, account, '/')
  await page.getByRole('searchbox').fill(word)
  await page.getByRole('searchbox').press('Enter')
  const found = page.getByRole('link', { name: word })
  await found.click()
  await choose(page, 'Enviar a la papelera')
  const sent = page.getByRole('status').filter({ hasText: 'Enviado a la papelera' })
  await expect(sent).toBeFocused()
  await expectAccessible(page)
  await button(page, 'Deshacer').click()
  await expect(page.getByText('El documento vuelve a estar con los demás.')).toBeVisible()
  expect(await countNamed(own, word)).toBe(1)

  await choose(page, 'Enviar a la papelera')
  await expect(sent).toBeVisible()
  // Al volver, la búsqueda no lo recuerda.
  await button(page, 'Volver').click()
  await expect(page).toHaveURL('/buscar')
  await expect(page.getByText(/^Cargando/)).toHaveCount(0)
  await expect(found).toHaveCount(0)
  await page.goto(`/coches/${vehicle}`)
  await expect(page.getByRole('heading', { name: 'Ibiza rojo' })).toBeVisible()
  await expect(page.getByText(/^Cargando/)).toHaveCount(0)
  await expect(found).toHaveCount(0)
})

test('AC-025: desde la papelera se recupera', async ({ page, account, own }) => {
  const word = `Embrague${randomUUID().slice(0, 6)}`
  await trash(own, word)
  await open(page, account, '/')
  await button(page, 'Menú').click()
  await page.getByRole('link', { name: 'Papelera' }).click()
  await row(page, word).getByRole('button', { name: 'Recuperar' }).click()
  await expect(page.getByText(`«${word}» vuelve a estar con los demás.`)).toBeVisible()
  await page.getByRole('link', { name: 'Ver el documento' }).click()
  await expect(page.getByRole('heading', { name: word })).toBeVisible()
  await expect(page.getByText(/papelera/)).toHaveCount(0)
  expect(await countNamed(own, word)).toBe(1)
})

test('AC-026: eliminar para siempre se pregunta antes, en la lista y en la ficha', async ({
  page,
  account,
  own,
}) => {
  test.slow()
  const [first, second] = [await trash(own, 'Frenos'), await trash(own, 'Ruedas')]
  await open(page, account, '/papelera')
  await expect(page.getByRole('listitem').getByRole('link')).toHaveText([/^Ruedas/, /^Frenos/])
  await expectAccessible(page)
  await row(page, 'Frenos').getByRole('button', { name: 'Eliminar para siempre' }).click()
  await expect(dialog(page)).toContainText('el fichero de «Frenos», sus anotaciones y sus vínculos')
  await expect(dialog(page)).toContainText('otros talleres pueden haberlo usado')
  await expectAccessible(page)
  expect(await statusOf(own, first)).toBe(200)
  await answer(page, 'Eliminar para siempre')
  const gone = page.getByRole('status').filter({ hasText: '«Frenos» se ha eliminado' })
  await expect(gone).toBeFocused()
  await expectAccessible(page)
  expect(await statusOf(own, first)).toBe(404)

  await page.getByRole('link', { name: 'Ruedas' }).click()
  await expect(page.getByText('Este documento está en la papelera.')).toBeVisible()
  await expectAccessible(page)
  await button(page, 'Eliminar para siempre').click()
  await answer(page, 'Eliminar para siempre')
  await expect(page).toHaveURL('/papelera')
  await expect(page.getByText('No hay nada en la papelera.')).toBeVisible()
  await expectAccessible(page)
  expect(await statusOf(own, second)).toBe(404)
})

test('AC-124: uno compartido no va a la papelera sin dejar de compartirlo', async ({
  page,
  account,
  own,
  neighbour,
  playwright,
  baseURL,
}) => {
  const id = await addToShare(own, 'Culata')
  await succeed(own.put(`/api/v1/documents/${id}/sharing`))
  const path = `/documentos/${id}`
  await open(page, await addColleague(own, playwright, baseURL), path)
  await button(page, 'Más opciones').click()
  await expect(dialog(page).getByRole('button', { name: /ompartir/ })).toHaveCount(0)
  await answer(page, 'Enviar a la papelera')
  await expect(dialog(page)).toContainText('Pide a quien es responsable de tu taller')
  await expectAccessible(page)
  await answer(page, 'Entendido')
  expect(await statusOf(neighbour, id)).toBe(200)

  await page.context().clearCookies()
  await open(page, account, path)
  await choose(page, 'Enviar a la papelera')
  await expectAccessible(page)
  await answer(page, 'Dejarlo como está')
  await expect(datum(page, 'Quién lo ve')).toHaveText('Todos los talleres')
  await choose(page, 'Enviar a la papelera')
  await answer(page, 'Dejar de compartir y enviar a la papelera')
  const sent = page.getByRole('status').filter({ hasText: 'Enviado a la papelera' })
  await expect(sent).toBeFocused()
  await expect(datum(page, 'Quién lo ve')).toHaveText('Solo tu taller')
  expect(await statusOf(neighbour, id)).toBe(404)
})

test('AC-125: si otro taller ya comparte el mismo fichero, se ofrece verlo', async ({
  page,
  account,
  own,
  neighbour,
}) => {
  const file = aNewPdf('el-mismo.pdf')
  const id = await addToShare(own, 'El nuestro', { file })
  const theirs = await addToShare(neighbour, 'El suyo', { file })
  await succeed(neighbour.put(`/api/v1/documents/${theirs}/sharing`))
  try {
    await open(page, account, `/documentos/${id}`)
    await choose(page, 'Compartir')
    await answer(page, 'Compartir')
    await expect(dialog(page).getByRole('alert')).toContainText('ya está compartido')
    await expectAccessible(page)
    await page.getByRole('link', { name: 'Ver el que ya está' }).click()
    await expect(page.getByRole('heading', { name: 'El suyo' })).toBeVisible()
    await expect(page.getByText('Todos los talleres. Lo comparte otro')).toBeVisible()
    await expect(button(page, 'Más opciones')).toHaveCount(0)
  } finally {
    await succeed(neighbour.delete(`/api/v1/documents/${theirs}/sharing`))
  }
})

test('la papelera se ve entera por partes, y cabe en una pantalla pequeña', async ({
  page,
  account,
  own,
}) => {
  for (let number = 1; number <= 21; number++) await trash(own, `Hoja ${number}`)
  await page.setViewportSize({ width: 320, height: 640 })
  await open(page, account, '/papelera')
  await row(page, 'Hoja 21').getByRole('button', { name: 'Recuperar' }).click()
  await expect(page.getByText('«Hoja 21» vuelve a estar con los demás.')).toBeVisible()
  await button(page, 'Ver más').click()
  await expect(page.getByRole('listitem')).toHaveCount(20)
  await expect(page.getByRole('listitem').last()).toBeFocused()
  await expect(page.getByRole('listitem').last()).toContainText('Hoja 1')
  await expect(button(page, 'Ver más')).toHaveCount(0)

  await page.evaluate(() => (document.documentElement.style.fontSize = '200%'))
  await expectNoSideScroll(page)
  await page.getByRole('button', { name: 'Eliminar para siempre' }).last().click()
  await expectNoSideScroll(page)
  await answer(page, 'Dejarlo en la papelera')
  await expect(page.getByRole('listitem')).toHaveCount(20)
})
