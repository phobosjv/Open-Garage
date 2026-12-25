import type { APIRequestContext, Page } from '@playwright/test'

import {
  addBook,
  button,
  goTo,
  loading,
  numbered,
  openViewer,
  pageNumber,
  scanOf,
  sheet,
} from './pdfs'
import {
  expect,
  expectAccessible,
  expectNoSideScroll,
  signIn,
  succeed,
  test,
  type Account,
} from './support'

const NAME = 'Buscar en este documento'
const finder = (page: Page) => page.getByRole('dialog', { name: 'Buscar dentro' })
const found = (page: Page) => finder(page).getByRole('listitem')

async function annotate(own: APIRequestContext, id: string, text: string, page: number | null) {
  await succeed(own.post(`/api/v1/documents/${id}/annotations`, { data: { text, page } }))
}

/** Abre el visor y espera a ver el documento. */
async function open(page: Page, account: Account, id: string) {
  await openViewer(page, account, id)
  await expect(button(page, NAME)).toBeEnabled()
  await expect(loading(page)).toHaveCount(0)
}

/** Lo busca en la ventana, ya abierta o no. */
async function lookFor(page: Page, text: string) {
  if ((await finder(page).count()) === 0) await button(page, NAME).click()
  await finder(page).getByRole('searchbox').fill(text)
  await finder(page).getByRole('searchbox').press('Enter')
}

/** Toca el resultado de esa página, y espera a verla. */
async function choose(page: Page, number: number) {
  await finder(page)
    .getByRole('button', { name: `pág. ${number}` })
    .first()
    .click()
  await expect(finder(page)).toHaveCount(0)
  await expect(pageNumber(page)).toHaveValue(String(number))
}

/** Lo que está en amarillo, y de eso, lo que se ve entero. */
function markedWords(page: Page): Promise<{ all: string[]; seen: string[] }> {
  return page.evaluate(() => {
    const box = document.querySelector('[aria-label="Páginas"]')!.getBoundingClientRect()
    const ranges = [...(CSS.highlights.get('found') ?? [])] as Range[]
    const seen = ranges.filter((range) => {
      const { top, bottom, left, right } = range.getBoundingClientRect()
      const isTall = top >= box.top && bottom <= box.bottom && bottom > top
      return isTall && left >= box.left && right <= box.right
    })
    return { all: ranges.map(String), seen: seen.map(String) }
  })
}

/** Busca en todos los documentos, abre lo que sale en esa página, y después la ventana. */
async function comeFromSearch(page: Page, account: Account, text: string, number: number) {
  await page.goto('/')
  await signIn(page, account)
  await page.getByRole('searchbox').fill(text)
  await page.getByRole('searchbox').press('Enter')
  await page.getByRole('switch', { name: 'Buscar dentro de los documentos' }).click()
  await page.getByRole('link', { name: `pág. ${number}` }).click()
  await expect(loading(page)).toHaveCount(0)
  await button(page, NAME).click()
}

test('AC-021: salen todos los sitios en orden, también lo escaneado, y se va a cada uno', async ({
  page,
  account,
  own,
}) => {
  test.slow()
  const scan = await scanOf(page, ['TORNILLOS DE LA CULATA', 'Setenta newton metro'])
  const book = numbered(12)
  for (const at of [2, 4, 7, 11]) book[at - 1] = { text: `En la ${at}, el par de la culata` }
  book[8] = { text: '' }
  const id = await addBook(own, 'Manual de taller', { pages: book, scan })
  await annotate(own, id, 'La culata ya se ha cambiado', null)
  await comeFromSearch(page, account, 'culata', 2)

  await expect(finder(page).getByRole('searchbox')).toHaveValue('culata')
  await expect(finder(page).getByText('6 resultados')).toBeVisible()
  await expect(found(page)).toContainText([
    'Anotación: La culata ya se ha cambiado',
    'En la 2, el par de la culata',
    'En la 4, el par de la culata',
    'En la 7, el par de la culata',
    'CULATA',
    'En la 11, el par de la culata',
  ])
  await expect(found(page).nth(4).locator('mark')).toHaveText('CULATA')
  await choose(page, 11)
  await expect.poll(async () => (await markedWords(page)).seen).toEqual(['culata'])

  // Al volver a abrirla sigue por el último, y de ahí se pasa al anterior.
  await button(page, NAME).click()
  await expect(found(page).nth(5).getByRole('button')).toBeFocused()
  await choose(page, 9)
  await expect(sheet(page, 9)).toBeInViewport()
  await expect(loading(page)).toHaveCount(0)
})

test('AC-021: con otras palabras cambia lo que está en amarillo, y siempre queda a la vista', async ({
  page,
  account,
  own,
}) => {
  const book = numbered(30)
  book[0] = { text: 'La bobina de encendido, inventada' }
  // Al final de la línea: con la página ampliada, queda fuera por la derecha.
  book[1] = { text: 'Una hoja inventada con letras de sobra delante de cada bujia' }
  book[24] = { text: 'La bujia y la bobina, de una hoja inventada' }
  await open(page, account, await addBook(own, 'Manual', { pages: book }))
  expect((await markedWords(page)).all).toEqual([])

  await lookFor(page, 'bobina')
  await choose(page, 1)
  await expect.poll(async () => (await markedWords(page)).seen).toEqual(['bobina'])

  for (let press = 0; press < 3; press++) await button(page, 'Ampliar').click()
  await lookFor(page, 'bujias')
  await expect(finder(page).getByText('2 resultados')).toBeVisible()
  await choose(page, 2)
  await expect.poll(async () => (await markedWords(page)).seen).toEqual(['bujia'])
  expect((await markedWords(page)).all).not.toContain('bobina')

  await lookFor(page, 'bobina bujia')
  await expect(finder(page).getByText('1 resultado', { exact: true })).toBeVisible()
  await choose(page, 25)
  await expect.poll(async () => (await markedWords(page)).seen).toEqual(['bujia', 'bobina'])
})

test('AC-021: si se cambia de página antes de que llegue la encontrada, no se vuelve a ella', async ({
  page,
  account,
  own,
}) => {
  const book = numbered(20)
  book[14] = { text: 'Hoja inventada, y al final|la culata' }
  // Con esta medida, al pie de una página asoma la siguiente.
  await page.setViewportSize({ width: 412, height: 839 })
  // Tan pesado que cada página se pide cuando se va a ella.
  const id = await addBook(own, 'Manual', { pages: book, weight: 200_000 })
  await open(page, account, id)
  const network = Promise.withResolvers<void>()
  await page.route(`**/documents/${id}/file*`, async (route) => {
    await network.promise
    await route.continue()
  })
  await lookFor(page, 'culata')
  await choose(page, 15)
  await goTo(page, 14)
  const place = () => page.getByLabel('Páginas', { exact: true }).evaluate((box) => box.scrollTop)
  const before = await place()
  network.resolve()
  await expect.poll(async () => (await markedWords(page)).all).toEqual(['culata'])
  // Al llegar, cada página se redondea a píxeles enteros: puede moverse uno, pero no saltar.
  expect(Math.abs((await place()) - before)).toBeLessThan(5)
  await expect(pageNumber(page)).toHaveValue('14')
})

test('AC-307: lo que se busca en un documento no deja rastro', async ({ page, account, own }) => {
  const book = numbered(5)
  book[2] = { text: 'La palabrarara de una hoja inventada' }
  await open(page, account, await addBook(own, 'Manual', { pages: book }))
  const asked: string[] = []
  page.on('request', (request) => asked.push(request.url()))
  await lookFor(page, 'palabrarara')
  await choose(page, 3)

  const kept = await page.evaluate(async () => {
    const copies = await Promise.all((await caches.keys()).map((name) => caches.open(name)))
    const saved = await Promise.all(copies.map((copy) => copy.keys()))
    const places = [localStorage, sessionStorage, history.state].map((one) => JSON.stringify(one))
    return [location.href, document.title, ...places, ...saved.flat().map(({ url }) => url)]
  })
  expect(asked.some((url) => url.includes('/searches'))).toBe(true)
  expect([...kept, ...asked].join('\n')).not.toMatch(/palabrarara/i)
  await page.reload()
  await button(page, NAME).click()
  await expect(finder(page).getByRole('searchbox')).toHaveValue('')
})

test('AC-404: se busca y se va a un sitio solo con el teclado', async ({ page, account, own }) => {
  const book = numbered(20)
  for (const at of [3, 12]) book[at - 1] = { text: `En la ${at}, una arandela inventada` }
  await open(page, account, await addBook(own, 'Manual', { pages: book }))
  await button(page, NAME).focus()
  await page.keyboard.press('Enter')
  await expect(finder(page).getByRole('searchbox')).toBeFocused()
  await page.keyboard.type('arandela')
  await page.keyboard.press('Enter')
  await expect(finder(page).getByRole('status').getByText('2 resultados')).toBeAttached()
  await expect(finder(page).getByRole('region', { name: 'Resultados' })).toBeFocused()
  // En Safari, el tabulador solo pasa por los botones si se ha pedido en sus ajustes.
  await finder(page).getByRole('button', { name: 'pág. 12' }).focus()
  await page.keyboard.press('Enter')
  await expect(pageNumber(page)).toHaveValue('12')
  await expect(button(page, NAME)).toBeFocused()

  await page.keyboard.press('Enter')
  await expect(finder(page).getByRole('button', { name: 'pág. 12' })).toBeFocused()
  await page.keyboard.press('Escape')
  await expect(finder(page)).toHaveCount(0)
  await expect(pageNumber(page)).toHaveValue('12')
})

test('AC-104, AC-401 y AC-403: buscar en un móvil pequeño y con la letra al doble', async ({
  page,
  account,
  own,
}) => {
  test.slow()
  const book = numbered(120)
  for (let at = 40; at < 100; at++) book[at] = { text: `Junta ${at + 1} ${'W'.repeat(60)}` }
  const id = await addBook(own, 'M'.repeat(150), { pages: book })
  await annotate(own, id, `La junta ${'x'.repeat(100)}`, null)
  await page.setViewportSize({ width: 320, height: 640 })
  await open(page, account, id)
  const check = async (shown: string[]) => {
    await expectAccessible(page)
    await page.evaluate(() => (document.documentElement.style.fontSize = '200%'))
    await expectNoSideScroll(page)
    for (const name of shown) await expect(button(page, name).first()).toBeInViewport({ ratio: 1 })
    await page.evaluate(() => (document.documentElement.style.fontSize = ''))
  }
  await check(['Volver', NAME, 'Más opciones'])
  await lookFor(page, 'junta')
  await expect(finder(page).getByText('61 resultados')).toBeVisible()
  await check(['Buscar', 'Borrar lo escrito'])

  await finder(page).getByRole('button', { name: 'Ver más' }).click()
  await expect(found(page)).toHaveCount(61)
  await expect(found(page).nth(50).getByRole('button')).toBeFocused()
  // Por muchos que haya, la caja y el botón de cerrar siguen a la vista.
  await expect(button(page, 'Cerrar')).toBeInViewport({ ratio: 1 })
  await expect(finder(page).getByRole('searchbox')).toBeInViewport({ ratio: 1 })
  await choose(page, 100)
  await button(page, NAME).click()
  await expect(found(page).nth(60).getByRole('button')).toBeInViewport({ ratio: 1 })
})
