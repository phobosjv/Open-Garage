import { randomUUID } from 'node:crypto'

import type { APIRequestContext, Locator, Page, PlaywrightWorkerArgs } from '@playwright/test'

import { addBook, button, goTo, loading, numbered, openViewer, pageNumber, sheet } from './pdfs'
import {
  expect,
  expectAccessible,
  expectNoSideScroll,
  signIn,
  succeed,
  test,
  type Account,
} from './support'

const opener = (page: Page) => page.getByRole('button', { name: /^Anotaciones/ })
const notes = (page: Page) => page.getByRole('dialog', { name: 'Anotaciones' })
const textIn = (place: Page | Locator) => place.getByRole('textbox', { name: 'Texto' })
const press = (place: Page | Locator, name: string) =>
  place.getByRole('button', { name, exact: true }).click()

async function open(page: Page, account: Account, id: string) {
  await openViewer(page, account, id)
  await expect(loading(page)).toHaveCount(0)
}

async function annotate(own: APIRequestContext, id: string, text: string, at: number | null) {
  const data = { text, page: at }
  const added = await succeed(own.post(`/api/v1/documents/${id}/annotations`, { data }))
  return ((await added.json()) as { id: string }).id
}

async function textsOf(own: APIRequestContext, id: string): Promise<string[]> {
  const found = await succeed(own.get(`/api/v1/documents/${id}/annotations`))
  return ((await found.json()) as { items: { text: string }[] }).items.map(({ text }) => text)
}

/** Otra persona del mismo taller, sin ser responsable, con la contraseña ya cambiada. */
async function aColleague(
  own: APIRequestContext,
  playwright: PlaywrightWorkerArgs['playwright'],
  baseURL: string | undefined,
) {
  const username = `prueba-${randomUUID().slice(0, 8)}`
  const created = await (await succeed(own.post('/api/v1/accounts', { data: { username } }))).json()
  const { temporary_password: temporary } = created as { temporary_password: string }
  const password = `una frase inventada ${randomUUID()}`
  const api = await playwright.request.newContext({ baseURL })
  await succeed(api.post('/api/v1/sessions', { data: { username, password: temporary } }))
  const change = { current_password: temporary, new_password: password }
  await succeed(api.put('/api/v1/accounts/me/password', { data: change }))
  return { account: { username, password, workshop: '' }, api }
}

test('AC-023: se anota en la página que se está viendo, y se corrige y se borra', async ({
  page,
  account,
  own,
}) => {
  const id = await addBook(own, 'Manual', { pages: numbered(60) })
  await open(page, account, id)
  await goTo(page, 42)
  await opener(page).click()
  await press(notes(page), 'Añadir anotación')
  await expect(textIn(notes(page))).toBeFocused()
  await expect(notes(page).getByRole('textbox', { name: 'Página' })).toHaveValue('42')
  await textIn(notes(page)).fill('El par correcto es 90 Nm')
  await press(notes(page), 'Guardar')
  const item = notes(page).getByRole('listitem')
  await expect(item).toBeFocused()
  const today = new Date().toLocaleDateString('es-ES', { dateStyle: 'long' })
  await expect(item).toContainText(`${account.username}, ${today}`)
  await press(notes(page), 'Cerrar')
  await expect(opener(page)).toHaveAccessibleName('Anotaciones: 1')

  // La misma, en la ficha.
  await button(page, 'Volver').click()
  await press(page.getByRole('listitem').filter({ hasText: '90 Nm' }), 'Corregir')
  await textIn(page).fill('El par correcto es 95 Nm')
  await press(page, 'Guardar')
  await page.getByRole('link', { name: 'pág. 42' }).click()
  await expect(pageNumber(page)).toHaveValue('42')
  expect(await textsOf(own, id)).toEqual(['El par correcto es 95 Nm'])

  await opener(page).click()
  await press(notes(page), 'Borrar')
  await press(page.getByRole('dialog', { name: '¿Borrar la anotación?' }), 'Borrar anotación')
  await expect(notes(page).getByText('Aún no hay ninguna.')).toBeVisible()
  expect(await textsOf(own, id)).toEqual([])
})

test('AC-122: de lo que escribe otra persona solo se ofrece lo que se puede', async ({
  page,
  account,
  own,
  playwright,
  baseURL,
}) => {
  const colleague = await aColleague(own, playwright, baseURL)
  const id = await addBook(own, 'Manual', { pages: numbered(2) })
  await annotate(own, id, 'De quien es responsable', null)
  await annotate(colleague.api, id, 'De otra persona', 1)
  await page.goto(`/documentos/${id}`)
  await signIn(page, colleague.account)
  const item = (text: string) => page.getByRole('listitem').filter({ hasText: text })
  await expect(item('De otra persona').getByRole('button')).toHaveText(['Corregir', 'Borrar'])
  await expect(item('De quien es responsable').getByRole('button')).toHaveCount(0)

  await page.context().clearCookies()
  await page.goto(`/documentos/${id}`)
  await signIn(page, account)
  await expect(item('De otra persona').getByRole('button')).toHaveText(['Borrar'])
  await press(item('De otra persona'), 'Borrar')
  await press(page.getByRole('dialog'), 'Borrar anotación')
  await expect(item('De otra persona')).toHaveCount(0)
  expect(await textsOf(own, id)).toEqual(['De quien es responsable'])
  await colleague.api.dispose()
})

test('AC-123: lo que se anota en uno compartido solo lo ve el taller', async ({
  page,
  account,
  own,
  neighbour,
}) => {
  const id = await addBook(neighbour, 'Compartido', { pages: numbered(2) })
  await succeed(neighbour.put(`/api/v1/documents/${id}/sharing`))
  await annotate(neighbour, id, 'Del otro taller', null)
  await open(page, account, id)
  await opener(page).click()
  await expect(notes(page).getByText(/^Solo las ve tu taller/)).toBeVisible()
  await expect(notes(page).getByText('Aún no hay ninguna.')).toBeVisible()
  await press(notes(page), 'Añadir anotación')
  await textIn(notes(page)).fill('Solo nuestra')
  await press(notes(page), 'Guardar')
  await expect(notes(page).getByRole('listitem')).toHaveCount(1)
  expect(await textsOf(own, id)).toEqual(['Solo nuestra'])
  expect(await textsOf(neighbour, id)).toEqual(['Del otro taller'])
  // Si se quedara compartido, lo encontrarían las demás pruebas.
  await succeed(neighbour.delete(`/api/v1/documents/${id}/sharing`))
})

test('AC-127: lo escrito a medias aguanta un cambio de página, un fallo y el fin de la sesión', async ({
  page,
  account,
  own,
}) => {
  const id = await addBook(own, 'Manual', { pages: numbered(20) })
  await open(page, account, id)
  await opener(page).click()
  await press(notes(page), 'Añadir anotación')
  await textIn(notes(page)).fill('A medias')
  await press(notes(page), 'Cerrar')
  await goTo(page, 12)
  // Lo que tarda en apuntarse la página en el historial: eso no es salir.
  await page.waitForTimeout(800)
  await expect(page.getByRole('dialog')).toHaveCount(0)

  await opener(page).click()
  await expect(textIn(notes(page))).toHaveValue('A medias')
  await page.context().setOffline(true)
  await press(notes(page), 'Guardar')
  await expect(notes(page).getByRole('alert')).toContainText('No hay conexión con el servidor')
  await page.context().setOffline(false)
  await page.context().clearCookies()
  await press(notes(page), 'Guardar')
  const session = page.getByRole('dialog', { name: 'Tu sesión ha terminado' })
  await session.getByLabel('Contraseña', { exact: true }).fill(account.password)
  await press(session, 'Entrar')
  await expect(session).toHaveCount(0)
  await expect(textIn(notes(page))).toHaveValue('A medias')

  await press(notes(page), 'Cerrar')
  await button(page, 'Volver').click()
  await press(page.getByRole('dialog', { name: '¿Salir sin guardar?' }), 'Seguir aquí')
  await opener(page).click()
  await press(notes(page), 'Guardar')
  await expect(notes(page).getByRole('listitem')).toContainText('A medias')
  expect(await textsOf(own, id)).toEqual(['A medias'])
})

test('AC-128: si alguien la borra mientras se corrige, no se pierde lo escrito', async ({
  page,
  account,
  own,
}) => {
  const id = await addBook(own, 'Manual', { pages: numbered(2) })
  const doomed = await annotate(own, id, 'Lo de antes', null)
  await open(page, account, id)
  await opener(page).click()
  await press(notes(page), 'Corregir')
  await textIn(notes(page)).fill('Lo de ahora')
  await succeed(own.delete(`/api/v1/documents/${id}/annotations/${doomed}`))
  await press(notes(page), 'Guardar')
  await expect(notes(page).getByRole('alert')).toHaveText('No se encontró la anotación')
  await expect(textIn(notes(page))).toHaveValue('Lo de ahora')
  await press(notes(page), 'Guardar')
  await expect(notes(page).getByRole('listitem')).toContainText('Lo de ahora')
  expect(await textsOf(own, id)).toEqual(['Lo de ahora'])
})

test('AC-404: se anota y se borra solo con el teclado', async ({ page, account, own }) => {
  const id = await addBook(own, 'Manual', { pages: numbered(3) })
  await open(page, account, id)
  await opener(page).focus()
  await page.keyboard.press('Enter')
  await button(page, 'Añadir anotación').focus()
  await page.keyboard.press('Enter')
  await expect(textIn(notes(page))).toBeFocused()
  await page.keyboard.type('Escrita a mano')

  // Con una ventana encima de otra, Escape solo cierra la de arriba.
  await button(page, 'Cancelar').focus()
  await page.keyboard.press('Enter')
  const question = page.getByRole('dialog', { name: '¿Descartar lo escrito?' })
  await expect(question).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(question).toHaveCount(0)
  await expect(textIn(notes(page))).toHaveValue('Escrita a mano')
  await button(page, 'Guardar').focus()
  await page.keyboard.press('Enter')
  await expect(notes(page).getByRole('listitem')).toBeFocused()

  await button(page, 'Borrar').focus()
  await page.keyboard.press('Enter')
  await button(page, 'Borrar anotación').focus()
  await page.keyboard.press('Enter')
  await expect(button(page, 'Añadir anotación')).toBeFocused()
  await page.keyboard.press('Escape')
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await expect(opener(page)).toBeFocused()
})

test('AC-104, AC-401 y AC-403: anotar en un móvil pequeño y con la letra al doble', async ({
  page,
  account,
  own,
}) => {
  test.slow()
  const id = await addBook(own, 'M'.repeat(150), { pages: numbered(3) })
  await annotate(own, id, `Un código muy largo: ${'W'.repeat(100)}`, null)
  await annotate(own, id, 'Con página', 99_999)
  await page.setViewportSize({ width: 320, height: 640 })
  await open(page, account, id)
  const check = async (...shown: Locator[]) => {
    await expectAccessible(page)
    await page.evaluate(() => (document.documentElement.style.fontSize = '200%'))
    await expectNoSideScroll(page)
    for (const one of shown) await expect(one).toBeInViewport({ ratio: 1 })
    await page.evaluate(() => (document.documentElement.style.fontSize = ''))
  }
  const bar = ['Volver', 'Buscar en este documento', 'Anotaciones: 2', 'Más opciones', 'Ampliar']
  const text = sheet(page, 1).getByText('Hoja 1, inventada')
  await check(text, ...bar.map((name) => button(page, name)))
  await opener(page).click()
  await check(button(page, 'Cerrar'))
  await notes(page).getByRole('button', { name: 'Borrar' }).first().click()
  await check()
  await press(page, 'Dejarla')
  await press(notes(page), 'Añadir anotación')
  await textIn(notes(page)).fill('Algo')
  await check(button(page, 'Cerrar'))
  await press(notes(page), 'Cancelar')
  await press(page, 'Descartar')
  await press(notes(page), 'Cerrar')
  await button(page, 'Volver').click()
  await expect(page.getByRole('heading', { name: 'Anotaciones' })).toBeVisible()
  await check()
})
