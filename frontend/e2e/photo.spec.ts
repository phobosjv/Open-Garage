import type { APIRequestContext, Locator, Page } from '@playwright/test'

import { lookAt, makePhoto } from './photos'
import {
  addVehicle,
  capture,
  expect,
  expectAccessible,
  expectNoSideScroll,
  signIn,
  test,
} from './support'

/** Evita las líneas de los tercios y los bordes. */
const POINTS = [
  [0.05, 0.05],
  [0.95, 0.05],
  [0.5, 0.5],
  [0.05, 0.95],
  [0.95, 0.95],
] as const

const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true })
const cover = (page: Page) => page.locator('main img')

/** Guarda, y da lo que sale del dispositivo. Playwright no deja ver el contenido de estos envíos. */
async function save(page: Page): Promise<Buffer> {
  await page.evaluate(() => {
    const send = window.fetch
    window.fetch = (url, init) => {
      if (init?.body instanceof Blob) Object.assign(window, { sentPhoto: init.body })
      return send(url, init)
    }
  })
  await button(page, 'Guardar').click()
  const sent = await page.waitForFunction(() => (window as { sentPhoto?: Blob }).sentPhoto)
  const bytes = await sent.evaluate(async (photo) => [
    ...new Uint8Array(await photo!.arrayBuffer()),
  ])
  return Buffer.from(bytes)
}

/** Los colores se parecen: al guardar en JPG cambian un poco. */
function expectAlike(actual: number[][], expected: number[][], margin = 6) {
  for (const [index, color] of actual.entries()) {
    for (const [channel, value] of color.entries()) {
      const wanted = expected[index]![channel]!
      const where = `punto ${index}, color ${channel}: ${value} y se esperaba ${wanted}`
      expect(Math.abs(value - wanted), where).toBeLessThanOrEqual(margin)
    }
  }
}

async function openPhotoPage(page: Page, account: Parameters<typeof signIn>[1], id: string) {
  await page.goto(`/coches/${id}/foto`)
  await signIn(page, account)
  await expect(page.getByLabel('Elegir una foto')).toBeAttached()
}

async function putPhoto(own: APIRequestContext, page: Page, id: string) {
  const { buffer: data } = await makePhoto(page, { width: 400, height: 300 })
  const headers = { 'Content-Type': 'image/jpeg' }
  const response = await own.put(`/api/v1/vehicles/${id}/photo`, { data, headers })
  expect(response.ok()).toBe(true)
}

test('AC-008: una foto 4:3 se ve, se guarda reducida y sin ubicación, y sale en el inicio', async ({
  page,
  account,
  own,
}) => {
  await addVehicle(own, 'Ibiza rojo')
  const photo = await makePhoto(page, { width: 4000, height: 3000 })
  await page.goto('/')
  await signIn(page, account)
  await page.getByRole('link', { name: 'Poner foto' }).click()
  await page.getByLabel('Elegir una foto').setInputFiles(photo)
  await expect(page.getByRole('heading', { name: 'Así queda' })).toBeVisible()
  await expect(cover(page)).toBeVisible()

  const sent = await save(page)
  const { width, height, colors } = await lookAt(page, sent, POINTS)
  expect([width, height]).toEqual([1200, 900])
  expectAlike(
    colors,
    POINTS.map(([x, y]) => [x * 255, y * 255, 0]),
  )
  expect(sent.includes('Exif')).toBe(false)
  await expect(page).toHaveURL('/')
  await expect(cover(page)).toHaveAttribute('src', /\/photo\?v=/)
  await page.getByRole('link', { name: /Ibiza rojo/ }).click()
  await expect(page.getByRole('heading', { name: 'Ibiza rojo' })).toBeVisible()
  await expect
    .poll(() => cover(page).evaluate((img: HTMLImageElement) => img.naturalWidth))
    .toBe(1200)
})

test('AC-009: la de un móvil en vertical se encuadra, y se guarda lo que había en el marco', async ({
  page,
  account,
  own,
}) => {
  const { id } = await addVehicle(own, 'Ibiza rojo')
  const photo = await makePhoto(page, { width: 2000, height: 1500, fromPhone: true })
  await openPhotoPage(page, account, id)
  await page.getByLabel('Elegir una foto').setInputFiles(photo)
  await expect(page.getByRole('heading', { name: 'Encuadra el coche' })).toBeVisible()

  // Ya girada: lo que en el fichero va de izquierda a derecha se ve de arriba abajo.
  const stage = page.getByRole('application')
  const frame = stage.locator('div')
  const start = await lookAt(page, await capture(frame), POINTS)
  // Girada mide 1500 × 2000, y el marco coge 1500 × 1125 del centro.
  const centered = POINTS.map(([x, y]) => [((437.5 + y * 1125) / 2000) * 255, (1 - x) * 255, 0])
  expectAlike(start.colors, centered)

  await page.getByLabel('Ampliar').fill('2')
  const box = (await stage.boundingBox())!
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2)
  await page.mouse.down()
  await page.mouse.move(box.x + box.width / 2 - 40, box.y + box.height / 2 + 30, { steps: 5 })
  await page.mouse.up()
  const framed = await lookAt(page, await capture(frame), POINTS)
  expect(framed.colors[2]).not.toEqual(start.colors[2])
  await button(page, 'Recortar').click()
  await expect(page.getByRole('heading', { name: 'Así queda' })).toBeVisible()

  const sent = await save(page)
  expect(sent.includes('Exif')).toBe(false)
  const saved = await lookAt(page, sent, POINTS)
  expect([saved.width, saved.height]).toEqual([748, 561])
  expectAlike(saved.colors, framed.colors)
})

test('AC-009: con dos dedos se amplía sin mover lo que hay entre ellos', async ({
  page,
  account,
  own,
  browserName,
  hasTouch,
}) => {
  test.skip(browserName !== 'chromium' || !hasTouch, 'solo Chrome deja simular dos dedos')
  const { id } = await addVehicle(own, 'Ibiza rojo')
  const photo = await makePhoto(page, { width: 1500, height: 2000 })
  await openPhotoPage(page, account, id)
  await page.getByLabel('Elegir una foto').setInputFiles(photo)
  const frame = page.getByRole('application').locator('div')
  await expect(frame).toBeVisible()
  const [center] = (await lookAt(page, await capture(frame), [[0.5, 0.5]])).colors

  const box = (await frame.boundingBox())!
  const middle = { x: box.x + box.width / 2, y: box.y + box.height / 2 }
  const client = await page.context().newCDPSession(page)
  const touch = (type: 'touchStart' | 'touchMove' | 'touchEnd', gaps: number[]) =>
    client.send('Input.dispatchTouchEvent', {
      type,
      touchPoints: gaps.map((gap, id) => ({ x: middle.x + gap, y: middle.y, id })),
    })
  await touch('touchStart', [-30])
  await touch('touchStart', [-30, 30])
  for (const gap of [40, 50, 60]) await touch('touchMove', [-gap, gap])
  await touch('touchEnd', [])

  await expect(page.getByLabel('Ampliar')).toHaveValue('2')
  const after = await lookAt(page, await capture(frame), [[0.5, 0.5]])
  expectAlike(after.colors, [center!])
})

test('AC-207: lo que no es una foto se rechaza, y el coche conserva la suya', async ({
  page,
  account,
  own,
}) => {
  const { id } = await addVehicle(own, 'Ibiza rojo')
  await putPhoto(own, page, id)
  await openPhotoPage(page, account, id)
  await expect(cover(page)).toBeVisible()
  const wrong = { name: 'foto.heic', mimeType: 'image/heic', buffer: Buffer.from('no es una foto') }
  await page.getByLabel('Elegir una foto').setInputFiles(wrong)
  await expect(page.getByRole('alert')).toHaveText(/no puede abrir esa foto. Prueba con una JPG/)
  await expect(cover(page)).toHaveAttribute('src', /\/photo\?v=/)
  const { photo_url } = await (await own.get(`/api/v1/vehicles/${id}`)).json()
  expect((await own.get(photo_url)).ok()).toBe(true)
})

test('AC-114: un PNG transparente queda sobre blanco, y una foto pequeña no se amplía', async ({
  page,
  account,
  own,
}) => {
  const { id } = await addVehicle(own, 'Ibiza rojo')
  const base64 = await page.evaluate(() => {
    const canvas = Object.assign(document.createElement('canvas'), { width: 400, height: 300 })
    return canvas.toDataURL('image/png').split(',')[1]!
  })
  const buffer = Buffer.from(base64, 'base64')
  await openPhotoPage(page, account, id)
  const photo = { name: 'pegatina.png', mimeType: 'image/png', buffer }
  await page.getByLabel('Elegir una foto').setInputFiles(photo)
  await expect(page.getByRole('heading', { name: 'Así queda' })).toBeVisible()
  const saved = await lookAt(page, await save(page), [[0.5, 0.5]])
  expect(saved).toEqual({ width: 400, height: 300, colors: [[255, 255, 255]] })
})

test('AC-018: quitar la foto se pregunta, y el teclado vuelve a su sitio', async ({
  page,
  account,
  own,
}) => {
  const { id } = await addVehicle(own, 'Ibiza rojo')
  await putPhoto(own, page, id)
  await page.goto(`/coches/${id}`)
  await signIn(page, account)
  await expect(cover(page)).toBeVisible()
  const question = page.getByRole('dialog', { name: '¿Quitar la foto?' })
  for (const answer of ['Dejarla', 'Quitar foto']) {
    // Con el teclado: Safari no lo deja en un botón que se pulsa con el dedo.
    await button(page, 'Más opciones').press('Enter')
    await button(page, 'Quitar foto').press('Enter')
    await expect(question).toContainText('Se borra para siempre')
    await question.getByRole('button', { name: answer }).press('Enter')
    await expect(question).toHaveCount(0)
    await expect(button(page, 'Más opciones')).toBeFocused()
  }
  await expect(page.getByRole('link', { name: 'Poner foto' })).toBeVisible()
  await page.goto('/')
  await expect(page.getByRole('link', { name: 'Poner foto' })).toBeVisible()
  const { photo_url } = await (await own.get(`/api/v1/vehicles/${id}`)).json()
  expect(photo_url).toBeNull()
})

test('AC-402: poner una foto solo con el teclado', async ({ page, account, own }) => {
  const { id } = await addVehicle(own, 'Ibiza rojo')
  const photo = await makePhoto(page, { width: 900, height: 1200 })
  await openPhotoPage(page, account, id)
  const press = async (name: string) => {
    const target = page.getByLabel(name).or(button(page, name))
    for (let i = 0; i < 12 && !(await isFocused(target)); i++) await page.keyboard.press('Tab')
    await expect(target).toBeFocused()
  }
  await press('Elegir una foto')
  // Chrome no lo abre si el equipo se queda parado a mitad de la pulsación: se pulsa otra vez.
  await expect(async () => {
    const choosing = page.waitForEvent('filechooser', { timeout: 5000 })
    await page.keyboard.press('Space')
    await (await choosing).setFiles(photo)
  }).toPass()
  await expect(page.getByRole('region', { name: 'Encuadra el coche' })).toBeFocused()
  await page.keyboard.press('Tab')
  await expect(page.getByRole('application')).toBeFocused()
  for (let i = 0; i < 3; i++) await page.keyboard.press('ArrowUp')
  await press('Ampliar')
  await page.keyboard.press('ArrowRight')
  await press('Recortar')
  await page.keyboard.press('Enter')
  await expect(page.getByRole('region', { name: 'Así queda' })).toBeFocused()
  await press('Guardar')
  await page.keyboard.press('Enter')
  await expect(page).toHaveURL(`/coches/${id}`)
  await expect(cover(page)).toHaveAttribute('src', /\/photo\?v=/)
})

const isLoaded = (photo: HTMLElement) => (photo as HTMLImageElement).naturalWidth > 0

const isFocused = (target: Locator) =>
  target.evaluateAll((found) => found.includes(document.activeElement as HTMLElement))

test('AC-113 y AC-205: si la sesión termina con la foto elegida, al volver a entrar sigue ahí', async ({
  page,
  account,
  own,
}) => {
  const { id } = await addVehicle(own, 'Ibiza rojo')
  const photo = await makePhoto(page, { width: 800, height: 600 })
  await openPhotoPage(page, account, id)
  await page.getByLabel('Elegir una foto').setInputFiles(photo)
  await page.context().clearCookies()
  await button(page, 'Guardar').click()
  const dialog = page.getByRole('dialog', { name: 'Tu sesión ha terminado' })
  await dialog.getByLabel('Contraseña', { exact: true }).fill(account.password)
  await dialog.getByRole('button', { name: 'Entrar' }).click()
  await expect(dialog).toHaveCount(0)
  await button(page, 'Guardar').click()
  await expect(page).toHaveURL(`/coches/${id}`)
  await expect(cover(page)).toHaveAttribute('src', /\/photo\?v=/)
})

test('AC-401, AC-403 y AC-104: cada paso es accesible y cabe en un móvil pequeño', async ({
  page,
  account,
  own,
}) => {
  test.slow()
  const { id } = await addVehicle(own, 'M'.repeat(60))
  const photo = await makePhoto(page, { width: 900, height: 1200 })
  await page.setViewportSize({ width: 320, height: 640 })
  await openPhotoPage(page, account, id)
  const check = async () => {
    await expectAccessible(page)
    await page.evaluate(() => (document.documentElement.style.fontSize = '200%'))
    await expectNoSideScroll(page)
    await page.evaluate(() => (document.documentElement.style.fontSize = ''))
  }
  await check()
  await page.getByLabel('Elegir una foto').setInputFiles(photo)
  await expect(page.getByRole('application')).toBeVisible()
  await check()
  await button(page, 'Recortar').click()
  await expect(cover(page)).toBeVisible()
  await check()
  await button(page, 'Guardar').click()
  await expect(page).toHaveURL(`/coches/${id}`)
  await button(page, 'Más opciones').click()
  await expectAccessible(page)
  await button(page, 'Quitar foto').click()
  await expectAccessible(page)
})

test('AC-602: solo se piden las fotos que se ven o están cerca', async ({ page, account, own }) => {
  // En una sola columna. Chrome considera cerca hasta unos 3.000 píxeles más abajo.
  await page.setViewportSize({ width: 320, height: 480 })
  const aliases = Array.from({ length: 14 }, (_, i) => `Coche ${String(i + 1).padStart(2, '0')}`)
  for (const alias of aliases) await putPhoto(own, page, (await addVehicle(own, alias)).id)
  const asked = new Set<string>()
  page.on('request', (request) => {
    if (request.url().includes('/photo?')) asked.add(request.url())
  })
  await page.goto('/coches')
  await signIn(page, account)
  await expect(cover(page)).toHaveCount(14)
  await expect.poll(() => cover(page).first().evaluate(isLoaded)).toBe(true)
  // Las que no se piden no avisan: hay que dejarles tiempo.
  await page.waitForTimeout(1000)
  expect(asked.size).toBeLessThan(14)
  await cover(page).last().scrollIntoViewIfNeeded()
  await expect.poll(() => cover(page).last().evaluate(isLoaded)).toBe(true)
})
