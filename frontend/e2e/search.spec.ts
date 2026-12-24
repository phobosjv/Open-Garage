import type { APIRequestContext, Locator, Page } from '@playwright/test'

import { addDocument, waitUntilRead } from './documents'
import {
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

const box = (page: Page) => page.getByRole('searchbox')
const inside = (page: Page) => page.getByRole('switch', { name: 'Buscar dentro de los documentos' })
const results = (page: Page) => page.getByRole('region', { name: 'Resultados' })
const heading = (page: Page, name: string) => page.getByRole('heading', { name, exact: true })

async function open(page: Page, account: Account, path = '/') {
  await page.goto(path)
  await signIn(page, account)
  await expect(box(page)).toBeVisible()
}

/** Con la tecla de buscar, como en un móvil. */
async function search(page: Page, text: string) {
  await box(page).fill(text)
  await box(page).press('Enter')
  await expect(page).toHaveURL('/buscar')
}

async function addCustomer(own: APIRequestContext, name: string, phone: string) {
  await succeed(own.post('/api/v1/customers', { data: { name, phone } }))
}

test('AC-010: una palabra encuentra coches, clientes y documentos', async ({
  page,
  account,
  own,
}) => {
  await Promise.all([
    addVehicle(own, 'La Vespa'),
    addCustomer(own, 'Marta, la de la Vespa', '600 000 000'),
    addDocument(own, { title: 'Vespa: despiece del motor', kind: 'parts' }),
    addDocument(own, { title: 'Esquema de la Vespa', kind: 'diagram' }),
    addDocument(own, { title: 'Otra cosa' }),
  ])
  await open(page, account)
  await search(page, 'vespa')
  await expect(results(page).getByRole('heading')).toHaveText([
    '1 coche',
    '1 cliente',
    '2 documentos',
  ])
  await expect(results(page).getByText('Despiece, en Motor')).toBeVisible()
  await expect(results(page).getByText('600 000 000')).toBeVisible()
  const call = results(page).getByRole('link', { name: 'Llamar a Marta, la de la Vespa' })
  await expect(call).toHaveAttribute('href', 'tel:600000000')
  await expect(page.getByRole('status')).toHaveText('1 coche, 1 cliente y 2 documentos')
})

test('AC-011: para un coche salen los cuatro títulos, y al quitarlo se repite sin él', async ({
  page,
  account,
  own,
}) => {
  const { id, model } = await addVehicle(own, 'Ibiza rojo')
  const other = await findModel(own, 'seat ibiza', ({ id, year_from, year_to }) => {
    const overlaps = year_from <= (model.year_to ?? 9999) && model.year_from <= (year_to ?? 9999)
    return id !== model.id && overlaps
  })
  await addDocument(own, { title: 'Frenos: tabla general' })
  await addDocument(own, { title: 'Frenos con otro motor', models: [other.id] })
  await addDocument(own, { title: 'Frenos del modelo', models: [model.id] })
  await addDocument(own, { title: 'Factura de los frenos', kind: 'invoice', vehicles: [id] })
  await addVehicle(own, 'El de los frenos')

  await open(page, account, `/coches/${id}`)
  const titles = ['De este coche', 'De su modelo', 'Mismo modelo, otro motor', 'General']
  await expect(page.getByRole('heading', { level: 2 })).toHaveText(titles)
  await search(page, 'frenos')
  await expect(results(page).getByRole('heading', { level: 3 })).toHaveText(titles)
  await expect(results(page).getByRole('heading', { level: 2 })).toHaveText(['4 documentos'])

  await page.getByRole('button', { name: 'Quitar Ibiza rojo' }).click()
  await expect(results(page).getByRole('heading')).toHaveText(['1 coche', '4 documentos'])
  await expect(box(page)).toHaveValue('frenos')
})

test('AC-012 y AC-013: lo que está dentro se avisa, y se ve con su página y resaltado', async ({
  page,
  account,
  own,
}) => {
  test.slow()
  const sheet = 'El par de apriete de la culata se comprueba en frío, en tres pasadas.'
  // Con menos de 20 letras, el worker toma la hoja por una foto y la lee con OCR, que tarda mucho más.
  const pages = Array.from(
    { length: 41 },
    (_, i) => `Hoja ${i + 1} de un manual inventado, sin más`,
  )
  const added = await Promise.all(
    ['Manual de taller', 'Otro manual', 'Un manual más'].map((title) =>
      addDocument(own, { title, pages: [...pages, `${sheet} ${title}`] }),
    ),
  )
  for (const { id } of added) await waitUntilRead(own, id)

  await open(page, account)
  await search(page, 'par culata')
  await expect(results(page)).toContainText('Ningún documento se llama así, pero 3 lo tienen')
  await page.getByRole('button', { name: 'Ver los 3 documentos' }).click()
  await expect(inside(page)).toBeChecked()
  await expect(heading(page, '3 documentos')).toBeVisible()
  const first = results(page).getByRole('listitem').first()
  await expect(first.locator('mark')).toHaveText(['par', 'culata'])
  await expect(first).toContainText(/pág\.\s*42/)
  await expect(first).toContainText('se comprueba en frío')
  await expectAccessible(page)
})

/** Una búsqueda con todo cambiado y sin estar arriba. Devuelve la altura a la que queda. */
async function searchWithEverything(page: Page, last: Locator): Promise<number> {
  await search(page, 'ibiza')
  await inside(page).click()
  await page.getByRole('button', { name: 'Filtrar' }).click()
  await page.getByLabel('Qué es').selectOption('Guía')
  await page.getByRole('button', { name: 'Ver documentos' }).click()
  await page.getByRole('button', { name: 'Ver todos' }).click()
  await last.scrollIntoViewIfNeeded()
  await page.evaluate(() => window.scrollBy(0, 60))
  return page.evaluate(() => window.scrollY)
}

test('AC-014 y AC-117: al volver, todo sigue igual, y cada búsqueda es la suya', async ({
  page,
  account,
  own,
}) => {
  const numbers = Array.from({ length: 9 }, (_, i) => i + 1)
  await Promise.all(numbers.map((n) => addVehicle(own, `Ibiza ${n}`)))
  await Promise.all(
    numbers.map((n) => addDocument(own, { title: `Ibiza, hoja ${n}`, kind: 'guide' })),
  )
  await open(page, account)
  const last = page.getByRole('link', { name: /Ibiza 9/ })
  const height = await searchWithEverything(page, last)
  expect(height).toBeGreaterThan(0)

  let asked = 0
  page.on('request', (request) => (asked += request.url().includes('-searches') ? 1 : 0))
  await last.click()
  await search(page, 'hoja')
  await expect(heading(page, '9 documentos')).toBeVisible()
  await page.goBack()
  await expect(heading(page, 'General')).toBeVisible()
  const before = asked
  await page.goBack()

  await expect(box(page)).toHaveValue('ibiza')
  await expect(inside(page)).toBeChecked()
  await expect(page.getByText('Solo: Guía')).toBeVisible()
  await expect(last).toBeVisible()
  await expect(heading(page, '9 documentos')).toBeVisible()
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBe(height)
  expect(asked, 'no se pide otra vez').toBe(before)
})

test('AC-101: «Ver más» trae los documentos que faltan, sin repetir', async ({
  page,
  account,
  own,
}) => {
  const titles = Array.from({ length: 23 }, (_, i) => `Boletín número ${i + 1}`)
  await Promise.all(titles.map((title) => addDocument(own, { title, kind: 'bulletin' })))
  await open(page, account)
  await search(page, 'boletín')
  const items = results(page).getByRole('listitem')
  await expect(items).toHaveCount(20)
  await page.getByRole('button', { name: 'Ver más' }).click()
  await expect(items).toHaveCount(23)
  await expect(items.nth(20)).toBeFocused()
  const shown = await items.locator('p:first-child').allTextContents()
  expect([...shown].sort()).toEqual([...titles].sort())
})

test('AC-112 y AC-115: sin palabras, solo con un filtro o un coche', async ({
  page,
  account,
  own,
}) => {
  await addVehicle(own, 'Ibiza rojo')
  await addDocument(own, { title: 'Discos', kind: 'guide', category: 'Discos y pastillas' })
  await addDocument(own, { title: 'Bujías', kind: 'guide' })
  await open(page, account, '/buscar')
  const asked: string[] = []
  page.on('request', (request) => asked.push(request.url()))
  await page.getByRole('button', { name: 'Buscar', exact: true }).click()
  await expect(results(page)).toContainText('Escribe qué buscas, o elige un coche o un filtro.')
  expect(asked.filter((url) => url.includes('-searches'))).toEqual([])

  await page.getByRole('button', { name: 'Filtrar' }).click()
  await expectAccessible(page)
  await page.getByLabel('De qué trata').selectOption('Frenos')
  await page.getByRole('button', { name: 'Ver documentos' }).click()
  await expect(page.getByText('Solo: Frenos')).toBeVisible()
  await expect(results(page).getByRole('listitem')).toHaveText(/Discos/)

  await page.getByRole('button', { name: 'Quitar el filtro' }).click()
  await expect(results(page)).toContainText('Escribe qué buscas')
  await page.getByRole('button', { name: 'Buscar para un coche' }).click()
  await expectAccessible(page)
  await page.getByRole('button', { name: /Ibiza rojo/ }).click()
  await expect(heading(page, '2 documentos')).toBeVisible()
  await expect(results(page).getByRole('heading', { level: 3 })).toHaveText(['General'])
  expect(asked.filter((url) => /(vehicle|customer)-searches/.test(url))).toEqual([])
})

test('AC-301: lo que se busca no queda en la dirección, el historial ni el dispositivo', async ({
  page,
  account,
  own,
}) => {
  const { id } = await addVehicle(own, 'Coche secreto', { plate: '0000BBB' })
  await open(page, account, `/coches/${id}`)
  await search(page, '0000bbb')
  await expect(page.getByText('Coche secreto')).toBeVisible()
  const traces = await page.evaluate(async () => {
    const names = 'caches' in window ? await caches.keys() : []
    const kept = names.map(async (name) => (await caches.open(name)).keys())
    return JSON.stringify([
      window.location.href,
      window.history.state,
      document.title,
      { ...localStorage },
      { ...sessionStorage },
      (await Promise.all(kept)).flat().map(({ url }) => url),
    ])
  })
  expect(traces.toLowerCase()).not.toMatch(/0000bbb|secreto/)
  expect(traces).not.toContain(id)

  await page.reload()
  await expect(box(page)).toHaveValue('')
  await expect(page.getByText('Coche secreto')).toHaveCount(0)
})

test('AC-402: buscar, filtrar y elegir un coche solo con el teclado', async ({
  page,
  account,
  own,
}) => {
  await addVehicle(own, 'Ibiza rojo')
  await addDocument(own, { title: 'Ibiza: distribución', kind: 'guide' })
  await open(page, account)
  await box(page).focus()
  await page.keyboard.type('ibiza')
  await page.keyboard.press('Enter')
  await expect(heading(page, '1 documento')).toBeVisible()

  await page.getByRole('button', { name: 'Filtrar' }).focus()
  await page.keyboard.press('Enter')
  await expect(page.getByRole('dialog', { name: 'Filtrar documentos' })).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(page.getByRole('button', { name: 'Filtrar' })).toBeFocused()

  await page.getByRole('button', { name: 'Buscar para un coche' }).focus()
  await page.keyboard.press('Enter')
  await page
    .getByRole('dialog')
    .getByRole('button', { name: /Ibiza rojo/ })
    .focus()
  await page.keyboard.press('Enter')
  await expect(page.getByRole('button', { name: 'Quitar Ibiza rojo' })).toBeVisible()
  await expect(results(page)).toBeFocused()

  await inside(page).focus()
  await page.keyboard.press('Space')
  await expect(inside(page)).toBeChecked()
  await expect(inside(page)).toBeFocused()
  await box(page).focus()
  await page.keyboard.press('Enter')
  await expect(results(page)).toBeFocused()
})

test('AC-104 y AC-401: textos largos, móvil pequeño y letra al doble', async ({
  page,
  account,
  own,
}) => {
  const long = 'M'.repeat(60)
  const { id } = await addVehicle(own, long)
  await addCustomer(own, long, '+34600000000')
  await addDocument(own, { title: `${long}${'W'.repeat(90)}`, vehicles: [id] })
  await page.setViewportSize({ width: 320, height: 640 })
  await open(page, account)
  await search(page, long)
  await expect(results(page).getByRole('heading')).toHaveText([
    '1 coche',
    '1 cliente',
    '1 documento',
  ])
  await expectAccessible(page)
  const check = async () => {
    for (const size of ['200%', '100%']) {
      await page.evaluate((value) => (document.documentElement.style.fontSize = value), size)
      await expectNoSideScroll(page)
      expect(await cutTexts(page), `textos cortados con la letra al ${size}`).toEqual([])
    }
  }
  await check()
  await page.getByRole('button', { name: 'Buscar para un coche' }).click()
  await page.getByRole('dialog').getByRole('button', { name: long }).click()
  await expect(heading(page, 'De este coche')).toBeVisible()
  await check()
  await page.getByRole('button', { name: 'Volver' }).click()
  await page.goto(`/coches/${id}`)
  await expect(heading(page, 'De este coche')).toBeVisible()
  await check()
})

function cutTexts(page: Page): Promise<string[]> {
  return page.evaluate(() =>
    [...document.querySelectorAll('main span, main p:not([role=status]), main li')]
      .filter((one) => one.clientWidth > 0 && one.scrollWidth > one.clientWidth + 1)
      .map((one) => one.className || one.outerHTML.slice(0, 80)),
  )
}
