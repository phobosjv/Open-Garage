import type { APIRequestContext, Locator, Page } from '@playwright/test'

import { makePhoto, type PickedFile } from './photos'
import {
  expect,
  expectAccessible,
  expectNoSideScroll,
  signIn,
  succeed,
  test,
  type Account,
} from './support'

/*
 * Cambian el nombre y el logo de toda la instalación, que los demás recorridos ven. Por eso van en
 * su propio proyecto, después de todos ellos y de uno en uno. Al terminar, la dejan como estaba al
 * instalarla.
 */
test.describe.configure({ mode: 'serial' })

const INSTALLATION = '/api/v1/installation'
const SCREEN = '/administracion/nombre-y-logo'
/** Quien administra la instalación de prueba. */
const ADMIN: Account = {
  username: process.env.E2E_USERNAME ?? '',
  password: process.env.E2E_PASSWORD ?? '',
  workshop: '',
}
const SHORT_NAME = 'Talleres Ruiz'
/** 40 letras, lo más largo que se admite (AC-110). */
const LONG_NAME = 'Talleres Mecánicos Hermanos Ruiz Sánchez'
/** Alargado, como tantos logos: cuatro veces más ancho que alto. */
const LOGO = { width: 512, height: 128 }
/** Los de Open Garage, que lleva la web: el logo mide 512 × 327 (ADR-0027). */
const OPEN_GARAGE_LOGO = '/logo-open-garage.png'
const OPEN_GARAGE_SHAPE = 512 / 327
const OPEN_GARAGE_ICON = '/icons/icon-192.png'
const BACK = 'Volver al de Open Garage'

interface Described {
  name: string
  logo_url: string | null
  icon_url: string | null
}

test.afterAll(async ({ admin }) => {
  await asInstalled(admin)
})

test('AC-304, AC-403 y AC-401: antes de entrar, solo el nombre y el logo', async ({
  page,
  admin,
}) => {
  const { logo_url, icon_url } = await brand(admin, page, SHORT_NAME)
  const asked: string[] = []
  page.on('request', (request) => {
    const { pathname, search } = new URL(request.url())
    if (pathname.startsWith('/api/')) asked.push(`${pathname}${search}`)
  })

  await page.goto('/entrar')

  const heading = page.getByRole('heading', { level: 1 })
  await expect(heading).toHaveAccessibleName(SHORT_NAME)
  await expect(page.getByRole('img')).toHaveCount(0)
  await expectShown(heading.locator('img'), logo_url!)
  await expect(page).toHaveTitle(`Entrar - ${SHORT_NAME}`)
  await expect(page.locator('link[rel="icon"]')).toHaveAttribute('href', icon_url!)
  // Además de preguntar si hay sesión, que contesta que no.
  const allowed = [`${INSTALLATION}`, logo_url, icon_url, '/api/v1/sessions/current']
  expect(asked).toContain(INSTALLATION)
  expect(asked.filter((path) => !allowed.includes(path))).toEqual([])
  const told = await (await succeed(page.request.get(INSTALLATION))).json()
  expect(Object.keys(told).sort()).toEqual(['icon_url', 'logo_url', 'name'])
  await expectAccessible(page)
})

test('AC-108 y AC-107: sin él dice «Open Garage», con su logo, y después lo recuerda', async ({
  page,
  admin,
}) => {
  const { logo_url } = await brand(admin, page, SHORT_NAME)
  const heading = page.getByRole('heading', { level: 1 })
  await page.route(`**${INSTALLATION}`, (route) => route.fulfill(serverFailure()))

  await page.goto('/entrar')
  await expect(heading).toHaveText('Open Garage')
  await expectShown(heading.locator('img'), OPEN_GARAGE_LOGO, OPEN_GARAGE_SHAPE)
  await expect(page).toHaveTitle('Entrar - Open Garage')

  await page.unroute(`**${INSTALLATION}`)
  await page.reload()
  await expect(heading).toHaveText(SHORT_NAME)

  let answer = () => {}
  const held = new Promise<void>((resolve) => (answer = resolve))
  await page.route(`**${INSTALLATION}`, async (route) => {
    await held
    await route.fulfill(serverFailure())
  })
  await watchNames(page)
  await page.reload()
  await expect(heading).toHaveText(SHORT_NAME)
  await expectShown(heading.locator('img'), logo_url!)
  await expect(page).toHaveTitle(`Entrar - ${SHORT_NAME}`)
  answer()
  await expect(heading).toHaveText(SHORT_NAME)
  expect(await namesSeen(page), 'lo que asomó al abrir').not.toContain('Open Garage')
})

test('AC-110 y AC-401: nombre largo y logo alargado, en un móvil pequeño con la letra al doble', async ({
  page,
  admin,
  account,
}) => {
  test.slow()
  const { logo_url } = await brand(admin, page, LONG_NAME)
  await page.setViewportSize({ width: 320, height: 640 })

  await page.goto('/entrar')
  const heading = page.getByRole('heading', { level: 1 })
  await expect(heading).toHaveText(LONG_NAME)
  await expectShown(heading.locator('img'), logo_url!)
  await checkSmallScreen(page, heading)

  await signIn(page, account)
  const title = page.getByRole('heading', { level: 1, name: account.workshop })
  await expect(title).toBeVisible()
  await expect(page).toHaveTitle(LONG_NAME)
  const banner = page.getByRole('banner')
  await expect(banner.getByRole('img')).toHaveCount(0)
  await expectShown(banner.locator('img'), logo_url!)
  await checkSmallScreen(page, title)
})

test('AC-010, AC-011 y AC-401: cambia el nombre y pone una foto del móvil, y se ve en todas partes', async ({
  page,
  browser,
  baseURL,
  admin,
}) => {
  test.slow()
  await asInstalled(admin)
  await openScreen(page)
  await expectAccessible(page)

  await page.getByLabel('Nombre de la aplicación').fill(SHORT_NAME)
  await page.getByRole('button', { name: 'Guardar' }).click()
  await expect(page.getByText('Nombre guardado.')).toBeVisible()
  await expect(page).toHaveTitle(`Nombre y logo - ${SHORT_NAME}`)

  // Guardada de lado, como las del móvil: se ve de 4000 × 3000.
  const photo = await makePhoto(page, { width: 3000, height: 4000, fromPhone: true })
  await page.getByLabel('Poner otro logo').setInputFiles(photo)
  await expect(page.getByText('Logo puesto.')).toBeVisible()
  const { logo_url, icon_url } = await current(admin)
  const logo = page.getByRole('banner').locator('img')
  await expectShown(logo, logo_url!, 4 / 3)
  expect(await sizeOf(logo), 'el que se envió: el servidor no lo cambia').toEqual([512, 384])
  await expect(page.locator('link[rel="icon"]')).toHaveAttribute('href', icon_url!)
  await expectAccessible(page)

  const stranger = await browser.newPage({ baseURL })
  await stranger.goto('/entrar')
  const heading = stranger.getByRole('heading', { level: 1 })
  await expect(heading).toHaveAccessibleName(SHORT_NAME)
  await expectShown(heading.locator('img'), logo_url!, 4 / 3)
  await expect(stranger).toHaveTitle(`Entrar - ${SHORT_NAME}`)
  await stranger.close()
})

test('AC-109: un PNG alargado y transparente no se deforma y sigue transparente', async ({
  page,
  admin,
}) => {
  await asInstalled(admin)
  await openScreen(page)

  await page.getByLabel('Poner otro logo').setInputFiles(await transparentPng(page, 1200, 300))
  await expect(page.getByText('Logo puesto.')).toBeVisible()

  const { logo_url } = await current(admin)
  const logo = page.getByRole('banner').locator('img')
  await expectShown(logo, logo_url!)
  expect(await sizeOf(logo), 'el que se envió: el servidor no lo cambia').toEqual([512, 128])
  expect(await alphaOf(logo), 'en una esquina y en el centro').toEqual([0, 255])
})

test('AC-205 y AC-206: lo que no se abre no se envía, y si nginx lo rechaza sigue el que había', async ({
  page,
  admin,
}) => {
  const { logo_url } = await brand(admin, page, SHORT_NAME)
  await openScreen(page)
  const sent: string[] = []
  page.on('request', (request) => (request.method() === 'PUT' ? sent.push(request.url()) : null))

  const svg = '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"/>'
  for (const [name, mimeType, content] of [
    ['logo.svg', 'image/svg+xml', svg],
    ['notas.txt', 'text/plain', 'Una nota'],
  ] as const) {
    await page
      .getByLabel('Cambiar logo')
      .setInputFiles({ name, mimeType, buffer: Buffer.from(content) })
    await expect(page.getByText(UNREADABLE)).toBeVisible()
  }
  expect(sent, 'lo que se ha enviado').toEqual([])

  // Así contesta nginx a lo que pasa de 1 MB: sin el formato de la API.
  const html = '<html><body><h1>413 Request Entity Too Large</h1></body></html>'
  await page.route(`**${INSTALLATION}/logo`, (route) =>
    route.fulfill({ status: 413, contentType: 'text/html', body: html }),
  )
  await page.getByLabel('Cambiar logo').setInputFiles(await transparentPng(page, 600, 150))
  await expect(page.getByText(TOO_HEAVY)).toBeVisible()
  await expectShown(page.getByRole('banner').locator('img'), logo_url!)
})

test('AC-012 y AC-401: volver al de Open Garage pregunta antes, y se ve en el acto', async ({
  page,
  admin,
}) => {
  await brand(admin, page, SHORT_NAME)
  await openScreen(page)

  await page.getByRole('button', { name: BACK }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog).toContainText('vuelven al logo de Open Garage')
  await expectAccessible(page)
  await dialog.getByRole('button', { name: BACK }).click()

  await expect(page.getByText('Ha vuelto el logo de Open Garage.')).toBeVisible()
  await expectShown(page.getByRole('banner').locator('img'), OPEN_GARAGE_LOGO, OPEN_GARAGE_SHAPE)
  await expect(page.locator('link[rel="icon"]')).toHaveAttribute('href', OPEN_GARAGE_ICON)
  const now = await current(admin)
  expect([now.logo_url, now.icon_url]).toEqual([null, null])
})

test('AC-013 y AC-401: sin logo propio, el de Open Garage en la entrada, la cabecera y la pestaña', async ({
  page,
  admin,
}) => {
  await asInstalled(admin)

  await page.goto('/entrar')
  const heading = page.getByRole('heading', { level: 1 })
  await expect(heading).toHaveAccessibleName('Open Garage')
  await expectShown(heading.locator('img'), OPEN_GARAGE_LOGO, OPEN_GARAGE_SHAPE)
  await expect(page.locator('link[rel="icon"]')).toHaveAttribute('href', OPEN_GARAGE_ICON)
  await expectAccessible(page)

  await openScreen(page)
  await expectShown(page.getByRole('banner').locator('img'), OPEN_GARAGE_LOGO, OPEN_GARAGE_SHAPE)
  await expect(page.getByText(/^Es el de Open Garage/)).toBeVisible()
  await expect(page.getByLabel('Poner otro logo')).toBeAttached()
  await expect(page.getByRole('button', { name: BACK })).toHaveCount(0)

  // Los iconos del móvil, que nombra el manifiesto, están y son imágenes.
  const { icons } = (await (await succeed(page.request.get('/manifest.webmanifest'))).json()) as {
    icons: { src: string }[]
  }
  for (const { src } of [...icons, { src: OPEN_GARAGE_ICON }]) {
    const reply = await succeed(page.request.get(src))
    expect(reply.headers()['content-type'], src).toBe('image/png')
  }
})

test('AC-304: a quien no administra, «Nombre y logo» le dice que no existe', async ({
  page,
  account,
}) => {
  await page.goto(SCREEN)
  await signIn(page, account)

  await expect(page.getByRole('heading', { name: 'Esta página no existe' })).toBeVisible()
})

/** Pone ese nombre y un logo alargado, como lo haría quien administra la instalación. */
async function brand(admin: APIRequestContext, page: Page, name: string): Promise<Described> {
  await succeed(admin.patch(INSTALLATION, { data: { name } }))
  const { buffer } = await makePhoto(page, { ...LOGO, type: 'image/png' })
  const headers = { 'Content-Type': 'image/png' }
  return (await succeed(admin.put(`${INSTALLATION}/logo`, { data: buffer, headers }))).json()
}

/** Como al instalarla: «Open Garage», sin logo propio. */
async function asInstalled(admin: APIRequestContext) {
  await succeed(admin.delete(`${INSTALLATION}/logo`))
  await succeed(admin.patch(INSTALLATION, { data: { name: 'Open Garage' } }))
}

/** El logo ha llegado entero y se ve con su forma, ni estirado ni cortado. */
async function expectShown(logo: Locator, url: string, shape = LOGO.width / LOGO.height) {
  await expect(logo).toHaveAttribute('src', url)
  await expect(logo).toBeVisible()
  await expect.poll(() => logo.evaluate((image: HTMLImageElement) => image.naturalWidth)).toBe(512)
  const box = (await logo.boundingBox())!
  expect(box.width / box.height).toBeCloseTo(shape, 1)
}

/** Sin fallos en claro y en oscuro, y con la letra al doble nada se sale ni se corta. */
async function checkSmallScreen(page: Page, heading: Locator) {
  await expectAccessible(page)
  await page.evaluate(() => (document.documentElement.style.fontSize = '200%'))
  await expectNoSideScroll(page)
  const cut = await heading.evaluate((element) => element.scrollWidth - element.clientWidth)
  expect(cut, 'píxeles del título que no caben').toBeLessThanOrEqual(0)
  await page.evaluate(() => (document.documentElement.style.fontSize = ''))
}

function serverFailure() {
  const error = { code: 'internal_error', message: 'Algo ha fallado', details: {} }
  return { status: 500, contentType: 'application/json', body: JSON.stringify({ error }) }
}

/** Desde la próxima vez que se abra, apunta cada nombre que enseñan la pestaña y la pantalla. */
async function watchNames(page: Page) {
  await page.addInitScript(() => {
    const seen: string[] = []
    Object.assign(window, { namesSeen: seen })
    const note = () => seen.push(document.title, document.body?.innerText ?? '')
    new MutationObserver(note).observe(document, {
      subtree: true,
      childList: true,
      characterData: true,
    })
  })
}

async function namesSeen(page: Page): Promise<string> {
  return page.evaluate(() => (window as unknown as { namesSeen: string[] }).namesSeen.join('\n'))
}

const UNREADABLE = 'No se ha podido abrir la imagen. Prueba con un PNG, un JPG o un WebP'
const TOO_HEAVY = 'El logo ocupa demasiado. Prueba con una imagen más sencilla'

/** «Nombre y logo», entrando como quien administra la instalación. */
async function openScreen(page: Page) {
  await page.goto(SCREEN)
  await signIn(page, ADMIN)
  await expect(page.getByRole('heading', { level: 1, name: 'Nombre y logo' })).toBeVisible()
}

/** Lo que mide de verdad el logo que se ve. */
async function sizeOf(logo: Locator): Promise<number[]> {
  return logo.evaluate((image: HTMLImageElement) => [image.naturalWidth, image.naturalHeight])
}

/** Lo que dice ahora el servidor. */
async function current(admin: APIRequestContext): Promise<Described> {
  return (await succeed(admin.get(INSTALLATION))).json()
}

/** Transparente, con un rectángulo opaco en el centro. */
async function transparentPng(page: Page, width: number, height: number): Promise<PickedFile> {
  const base64 = await page.evaluate(
    ({ width, height }) => {
      const canvas = Object.assign(document.createElement('canvas'), { width, height })
      const brush = canvas.getContext('2d')!
      brush.fillStyle = 'rgb(29 78 137)'
      brush.fillRect(width / 4, height / 4, width / 2, height / 2)
      return canvas.toDataURL('image/png').split(',')[1]!
    },
    { width, height },
  )
  return { name: 'logo.png', mimeType: 'image/png', buffer: Buffer.from(base64, 'base64') }
}

/** Lo opaco que es el logo que se ve, en una esquina y en el centro: de 0 a 255. */
async function alphaOf(logo: Locator): Promise<number[]> {
  return logo.evaluate((image: HTMLImageElement) => {
    const canvas = document.createElement('canvas')
    canvas.width = image.naturalWidth
    canvas.height = image.naturalHeight
    const brush = canvas.getContext('2d')!
    brush.drawImage(image, 0, 0)
    const at = (x: number, y: number) => brush.getImageData(x, y, 1, 1).data[3]!
    return [at(0, 0), at(canvas.width / 2, canvas.height / 2)]
  })
}
