import type { Locator, Page } from '@playwright/test'

import { addDocument } from './documents'
import {
  aBook,
  addBook,
  aPageLink,
  button,
  goTo,
  loading,
  numbered,
  openViewer,
  pageNumber,
  scanOf,
  sheet,
} from './pdfs'
import { lookAt, makePhoto } from './photos'
import {
  capture,
  expect,
  expectAccessible,
  expectNoSideScroll,
  signIn,
  succeed,
  test,
  type Account,
} from './support'

// Playwright las esconde, y en un ordenador ocupan sitio.
test.use({ launchOptions: { ignoreDefaultArgs: ['--hide-scrollbars'] } })

const pages = (page: Page) => page.getByRole('region', { name: 'Páginas', exact: true })
const widthOf = async (page: Page, number: number) =>
  (await sheet(page, number).boundingBox())!.width

async function centerOf(item: Locator): Promise<[x: number, y: number]> {
  const { x, y, width, height } = (await item.boundingBox())!
  return [x + width / 2, y + height / 2]
}

/** Busca dentro de los documentos, y abre lo que se ha encontrado en esa página. */
async function openFound(page: Page, account: Account, text: string, number: number) {
  await page.goto('/')
  await signIn(page, account)
  await page.getByRole('searchbox').fill(text)
  await page.getByRole('searchbox').press('Enter')
  await expect(page).toHaveURL('/buscar')
  await page.getByRole('switch', { name: 'Buscar dentro de los documentos' }).click()
  await page.getByRole('link', { name: `pág. ${number}` }).click()
  await expect(page).toHaveURL(/\/documentos\/[0-9a-f-]{36}\/ver$/)
}

/** Lo que está en amarillo y se ve. */
function markedWords(page: Page): Promise<string[]> {
  return page.evaluate(() => {
    const box = document.querySelector('[aria-label="Páginas"]')!.getBoundingClientRect()
    return [...(CSS.highlights.get('found') ?? [])]
      .map((one) => one as Range)
      .filter((range) => {
        const { top, bottom } = range.getBoundingClientRect()
        return top >= box.top && bottom <= box.bottom
      })
      .map(String)
  })
}

test('AC-019 y AC-307: se abre por la página encontrada, y no deja rastro', async ({
  page,
  account,
  own,
}) => {
  const book = numbered(60)
  // Al final de la página: en un ordenador no cabe entera.
  book[41] = { text: 'Una hoja inventada|El par de apriete de la culata, en frio' }
  await addBook(own, 'Manual de taller', { pages: book })
  await openFound(page, account, 'apriete culata', 42)
  await expect(pageNumber(page)).toHaveValue('42')
  await expect(sheet(page, 42)).toContainText('El par de apriete de la culata')
  await expect(loading(page)).toHaveCount(0)
  await expect.poll(() => markedWords(page)).toEqual(['apriete', 'culata'])

  const kept = await page.evaluate(async () => {
    const copies = await Promise.all((await caches.keys()).map((name) => caches.open(name)))
    const saved = await Promise.all(copies.map((copy) => copy.keys()))
    const places = [localStorage, sessionStorage, history.state].map((one) => JSON.stringify(one))
    return [location.href, document.title, ...places, ...saved.flat().map(({ url }) => url)]
  })
  expect(kept.join('\n')).not.toMatch(/culata|apriete|Manual de taller|\/api\//i)
  await button(page, 'Volver').click()
  await expect(page.getByRole('searchbox')).toHaveValue('apriete culata')
  await expect(page.getByRole('link', { name: 'pág. 42' })).toBeVisible()
})

test('AC-020: se desliza, y se va a una página o a un capítulo', async ({ page, account, own }) => {
  const chapters = [
    ['Motor', 1],
    ['Frenos', 30],
  ] as const
  await openViewer(page, account, await addBook(own, 'Manual', { pages: numbered(60), chapters }))
  await expect(sheet(page, 1)).toContainText('Hoja 1, inventada')
  const { height } = (await sheet(page, 1).boundingBox())!
  await pages(page).evaluate((box, down) => box.scrollBy(0, down), height * 2)
  await expect(pageNumber(page)).toHaveValue('3')
  await expect(sheet(page, 3)).toContainText('Hoja 3, inventada')

  await goTo(page, 17)
  await expect(sheet(page, 17)).toContainText('Hoja 17, inventada')
  await expect(sheet(page, 17)).toBeInViewport()

  await button(page, 'Más opciones').click()
  await button(page, 'Índice').click()
  await button(page, 'Frenos').click()
  await expect(pageNumber(page)).toHaveValue('30')
  await expect(sheet(page, 30)).toBeInViewport()
  await expect(page.getByRole('status').getByText('Página 30 de 60')).toBeAttached()
})

test('AC-020: se amplía sin cambiar de página, y al recargar sigue por ella', async ({
  page,
  account,
  own,
}) => {
  const id = await addBook(own, 'Manual', { pages: numbered(60) })
  await page.goto(`/documentos/${id}`)
  await signIn(page, account)
  await page.getByRole('link', { name: 'Abrir' }).click()
  await goTo(page, 30)
  await expect(sheet(page, 30)).toContainText('Hoja 30, inventada')
  const before = await widthOf(page, 30)
  await button(page, 'Ampliar').click()
  await expect.poll(() => widthOf(page, 30)).toBeGreaterThan(before * 1.2)
  await expect(pageNumber(page)).toHaveValue('30')
  await button(page, 'Reducir').click()
  await expect.poll(() => widthOf(page, 30)).toBeLessThan(before * 1.05)

  await expect.poll(() => page.evaluate(() => JSON.stringify(history.state))).toContain('30')
  await page.reload()
  await expect(pageNumber(page)).toHaveValue('30')
  await expect(sheet(page, 30)).toContainText('Hoja 30, inventada')
  await button(page, 'Volver').click()
  await expect(page).toHaveURL(`/documentos/${id}`)
})

test('AC-020: en un ordenador, la barra de desplazamiento no hace bailar la página', async ({
  page,
  account,
  own,
  isMobile,
}) => {
  test.skip(isMobile, 'En un móvil no ocupa sitio')
  await openViewer(page, account, await addBook(own, 'Una hoja', { pages: numbered(1) }))
  await expect(sheet(page, 1)).toContainText('Hoja 1, inventada')
  const { height } = (await pages(page).boundingBox())!
  const bars = page.viewportSize()!.height - height
  // Un alto en el que la hoja solo cabe si hay barra, que es cuando no hace falta.
  await page.setViewportSize({ width: 700, height: 980 + bars })
  const sizes = await page.evaluate(async () => {
    const seen = new Set<number>()
    for (let frame = 0; frame < 60; frame++) {
      await new Promise(requestAnimationFrame)
      if (frame > 30) seen.add(document.querySelector('.page')!.clientHeight)
    }
    return [...seen]
  })
  expect(sizes).toHaveLength(1)
})

test('AC-020: con un doble toque se amplía lo que se ha tocado, y con otro se vuelve', async ({
  page,
  account,
  own,
  hasTouch,
}) => {
  test.skip(!hasTouch, 'Hace falta una pantalla táctil')
  await openViewer(page, account, await addBook(own, 'Manual', { pages: numbered(3) }))
  const text = page.getByText('Hoja 1, inventada')
  const center = await centerOf(text)
  const tapTwice = async () => {
    await page.touchscreen.tap(...center)
    await page.touchscreen.tap(...center)
  }
  await tapTwice()
  await expect.poll(() => widthOf(page, 1)).toBeGreaterThan(900)
  await expect(text).toBeVisible() // mientras se vuelve a dibujar, el texto no está
  const [x, y] = await centerOf(text)
  expect(x).toBeCloseTo(center[0], -1)
  expect(y).toBeCloseTo(center[1], -1)
  await page.waitForTimeout(400) // si no, contaría como el tercer toque
  await tapTwice()
  await expect.poll(() => widthOf(page, 1)).toBeLessThan(420)
})

test('AC-020: un enlace del documento lleva a su página', async ({ page, account, own }) => {
  const book = [
    { text: 'Portada de un manual inventado', annotations: [aPageLink(9)] },
    ...numbered(9),
  ]
  const id = await addBook(own, 'Manual', { pages: book })
  await openViewer(page, account, id)
  await sheet(page, 1).getByRole('link').click()
  await expect(pageNumber(page)).toHaveValue('9')
  await expect(page).toHaveURL(`/documentos/${id}/ver`)
})

test('AC-022: una foto se ve derecha, entera, y se amplía', async ({ page, account, own }) => {
  await page.goto('/')
  await signIn(page, account)
  await expect(page.getByRole('searchbox')).toBeVisible()
  const width = 1600 + Math.floor(Math.random() * 400)
  const file = await makePhoto(page, { width, height: 1200, fromPhone: true })
  const { id } = await addDocument(own, { title: 'Etiqueta', kind: 'photo', file })
  await page.goto(`/documentos/${id}`)
  await page.getByRole('link', { name: 'Abrir' }).click()
  const photo = page.getByRole('img', { name: 'Etiqueta' })
  await expect(button(page, 'Ampliar')).toBeEnabled()
  await expect(photo).toBeInViewport({ ratio: 1 })
  await expect(page.getByText(/página/i)).toHaveCount(0)

  // Girada un cuarto a la derecha: la izquierda de la guardada, sin rojo, queda arriba.
  const [top, bottom] = [0.02, 0.98]
  const seen = await lookAt(page, await capture(photo), [
    [0.5, top],
    [0.5, bottom],
  ])
  expect(seen.height).toBeGreaterThan(seen.width)
  expect(seen.colors[0]![0]).toBeLessThan(40)
  expect(seen.colors[1]![0]).toBeGreaterThan(215)

  const { width: before } = (await photo.boundingBox())!
  await button(page, 'Ampliar').click()
  const { width: after } = (await photo.boundingBox())!
  expect(after).toBeCloseTo(before * 1.25, 0)
})

test('AC-120: una página escaneada se abre por ella, sin nada en amarillo', async ({
  page,
  account,
  own,
}) => {
  test.slow()
  const scan = await scanOf(page, ['PAR DE APRIETE DE LA CULATA', 'Setenta newton metro'])
  await addBook(own, 'Escaneado', {
    pages: [{ text: 'Portada de un manual inventado' }, { text: '' }],
    scan,
  })
  await openFound(page, account, 'culata', 2)
  await expect(pageNumber(page)).toHaveValue('2')
  await expect(loading(page)).toHaveCount(0)
  await expect(page.getByRole('alert')).toHaveCount(0)
  const { colors } = await lookAt(page, await capture(sheet(page, 2)), [[0.9, 0.05]])
  expect(colors[0]!.every((color) => color > 240)).toBe(true)
  expect(await markedWords(page)).toEqual([])
})

test('AC-121: una página que no existe lleva a la última, y lo dice', async ({
  page,
  account,
  own,
}) => {
  const id = await addBook(own, 'Manual', { pages: numbered(60) })
  const data = { text: 'Ojo con el retén', page: 900 }
  await succeed(own.post(`/api/v1/documents/${id}/annotations`, { data }))
  const last = page.getByText('Este documento tiene 60 páginas. Esta es la última.')
  await openFound(page, account, 'retén', 900)
  await expect(last).toBeVisible()
  await expect(pageNumber(page)).toHaveValue('60')
  await expect(sheet(page, 60)).toContainText('Hoja 60, inventada')

  await goTo(page, 5)
  await expect(last).toHaveCount(0)
  await goTo(page, 61)
  await expect(last).toBeVisible()
  await expect(pageNumber(page)).toHaveValue('60')
})

test('AC-404: solo con el teclado, y con un lector de pantalla', async ({ page, account, own }) => {
  const id = await addBook(own, 'Manual', { pages: numbered(20) })
  await openViewer(page, account, id)
  await expect(page.getByRole('heading', { name: 'Manual' })).toBeFocused()
  await expect(loading(page)).toHaveCount(0)
  await pages(page).focus()
  for (let press = 0; press < 3; press++) await page.keyboard.press('PageDown')
  await expect(pageNumber(page)).not.toHaveValue('1')
  await page.keyboard.press('Home')
  await expect(pageNumber(page)).toHaveValue('1')
  const before = await widthOf(page, 1)
  await page.keyboard.press('+')
  await expect.poll(() => widthOf(page, 1)).toBeGreaterThan(before * 1.2)
  await page.keyboard.press('0')
  await expect.poll(() => widthOf(page, 1)).toBeCloseTo(before, 0)
  await pageNumber(page).focus()
  await page.keyboard.type('12')
  await page.keyboard.press('Enter')
  await expect(page.getByRole('status').getByText('Página 12 de 20')).toBeAttached()
  await expect(sheet(page, 12).getByText('Hoja 12, inventada')).toBeVisible()
  await button(page, 'Volver').focus()
  await page.keyboard.press('Enter')
  await expect(page).toHaveURL(`/documentos/${id}`)
})

test('AC-104, AC-401 y AC-403: el visor en un móvil pequeño y con la letra al doble', async ({
  page,
  account,
  own,
}) => {
  test.slow()
  const chapters = [['W'.repeat(80), 2]] as const
  const file = aBook('manual.pdf', { pages: numbered(300), chapters })
  const { id } = await addDocument(own, { title: 'M'.repeat(150), file })
  await page.setViewportSize({ width: 320, height: 640 })
  await openViewer(page, account, id)
  await expect(loading(page)).toHaveCount(0)
  const check = async () => {
    await expectAccessible(page)
    await page.evaluate(() => (document.documentElement.style.fontSize = '200%'))
    await expectNoSideScroll(page)
    for (const name of ['Volver', 'Más opciones', 'Reducir', 'Ampliar'])
      await expect(button(page, name)).toBeInViewport({ ratio: 1 })
    await page.evaluate(() => (document.documentElement.style.fontSize = ''))
  }
  await check()
  await button(page, 'Más opciones').click()
  await check()
  await button(page, 'Índice').click()
  await check()
})

test('AC-603: el visor solo se descarga al abrir un documento, y no pesa', async ({
  page,
  account,
  own,
  baseURL,
}) => {
  const id = await addBook(own, 'Manual', { pages: numbered(3) })
  let bytes = 0
  page.context().on('requestfinished', async (request) => {
    if (!request.url().includes('/assets/pdf')) return
    const { responseBodySize, responseHeadersSize } = await request.sizes()
    bytes += responseBodySize + responseHeadersSize
  })
  await page.goto('/')
  await signIn(page, account)
  await page.getByRole('searchbox').fill('manual')
  await page.getByRole('searchbox').press('Enter')
  await page.getByRole('link', { name: 'Manual' }).click()
  await expect(page.getByRole('link', { name: 'Abrir' })).toBeVisible()
  await page.waitForLoadState('networkidle')
  expect(bytes).toBe(0)
  await page.getByRole('link', { name: 'Abrir' }).click()
  await expect(page).toHaveURL(`/documentos/${id}/ver`)
  await expect(sheet(page, 1)).toContainText('Hoja 1, inventada')
  await page.waitForLoadState('networkidle')
  expect(bytes).toBeGreaterThan(100_000)
  // El de desarrollo no comprime.
  if (!baseURL?.endsWith(':4173')) expect(bytes).toBeLessThan(700_000)
})
