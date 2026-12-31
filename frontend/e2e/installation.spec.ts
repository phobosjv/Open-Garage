import type { APIRequestContext, Locator, Page } from '@playwright/test'

import { makePhoto } from './photos'
import { expect, expectAccessible, expectNoSideScroll, signIn, succeed, test } from './support'

/*
 * Cambian el nombre y el logo de toda la instalación, que los demás recorridos ven. Por eso van en
 * su propio proyecto, después de todos ellos y de uno en uno. Al terminar, la dejan como estaba al
 * instalarla.
 */
test.describe.configure({ mode: 'serial' })

const INSTALLATION = '/api/v1/installation'
const SHORT_NAME = 'Talleres Ruiz'
/** 40 letras, lo más largo que se admite (AC-110). */
const LONG_NAME = 'Talleres Mecánicos Hermanos Ruiz Sánchez'
/** Alargado, como tantos logos: cuatro veces más ancho que alto. */
const LOGO = { width: 512, height: 128 }

interface Described {
  name: string
  logo_url: string | null
  icon_url: string | null
}

test.afterAll(async ({ admin }) => {
  await succeed(admin.delete(`${INSTALLATION}/logo`))
  await succeed(admin.patch(INSTALLATION, { data: { name: 'Open Garage' } }))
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

test('AC-108 y AC-107: sin él dice «Open Garage», y después lo recuerda', async ({
  page,
  admin,
}) => {
  const { logo_url } = await brand(admin, page, SHORT_NAME)
  const heading = page.getByRole('heading', { level: 1 })
  await page.route(`**${INSTALLATION}`, (route) => route.fulfill(serverFailure()))

  await page.goto('/entrar')
  await expect(heading).toHaveText('Open Garage')
  await expect(heading.locator('img')).toHaveCount(0)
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

/** Pone ese nombre y un logo alargado, como lo haría quien administra la instalación. */
async function brand(admin: APIRequestContext, page: Page, name: string): Promise<Described> {
  await succeed(admin.patch(INSTALLATION, { data: { name } }))
  const { buffer } = await makePhoto(page, { ...LOGO, type: 'image/png' })
  const headers = { 'Content-Type': 'image/png' }
  return (await succeed(admin.put(`${INSTALLATION}/logo`, { data: buffer, headers }))).json()
}

/** El logo ha llegado entero y se ve con su forma, ni estirado ni cortado. */
async function expectShown(logo: Locator, url: string) {
  await expect(logo).toHaveAttribute('src', url)
  await expect(logo).toBeVisible()
  await expect.poll(() => logo.evaluate((image: HTMLImageElement) => image.naturalWidth)).toBe(512)
  const box = (await logo.boundingBox())!
  expect(box.width / box.height).toBeCloseTo(LOGO.width / LOGO.height, 1)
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
