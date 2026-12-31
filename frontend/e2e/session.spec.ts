import { expect, expectAccessible, expectNoSideScroll, signIn, test } from './support'

const UNREACHABLE = /No hay conexión con el servidor/
/** El de desarrollo no comprime ni pone cabeceras: eso es de nginx. */
const isDevServer = (baseURL?: string) => baseURL?.endsWith(':4173') ?? false

test('AC-001 y AC-302: entra, sale y al volver atrás no se ve nada', async ({ page, account }) => {
  await page.goto('/')
  await signIn(page, account)
  await expect(page.getByRole('heading', { name: account.workshop })).toBeVisible()
  await expect(page).toHaveURL('/')

  await page.goto('/cuenta/contrasena')
  await expect(page.getByLabel('Contraseña nueva')).toBeVisible()
  await page.goto('/')
  await page.getByRole('button', { name: 'Menú' }).click()
  await page.getByRole('button', { name: 'Salir' }).click()
  await expect(page.getByLabel('Usuario')).toBeVisible()

  await page.goBack()
  await expect(page.getByLabel('Usuario')).toBeVisible()
  await expect(page.getByLabel('Contraseña nueva')).toHaveCount(0)
  await page.goForward()
  await expect(page.getByLabel('Usuario')).toBeVisible()
  await expect(page.getByText(account.workshop)).toHaveCount(0)
})

test('AC-302: la web no guarda nada en el dispositivo', async ({ page, account }) => {
  await page.goto('/')
  await signIn(page, account)
  await expect(page.getByRole('heading', { name: account.workshop })).toBeVisible()
  await page.reload()
  await expect(page.getByRole('heading', { name: account.workshop })).toBeVisible()

  const kept = await page.evaluate(async () => {
    const names = 'caches' in window ? await caches.keys() : []
    const lists = await Promise.all(
      names.map(async (name) => (await (await caches.open(name)).keys()).map(({ url }) => url)),
    )
    const databases = await indexedDB.databases()
    return {
      // Solo el nombre y el logo de la aplicación, que no son de nadie (ADM-R006).
      storage: { ...localStorage, ...sessionStorage } as Record<string, string>,
      // Solo el control de versiones de la propia copia de la aplicación.
      databases: databases.map(({ name }) => name).filter((name) => !name?.startsWith('workbox')),
      cached: lists.flat().map((url) => new URL(url).pathname),
    }
  })
  expect(Object.keys(kept.storage)).toEqual(['instalacion'])
  expect(Object.keys(JSON.parse(kept.storage.instalacion!)).sort()).toEqual([
    'iconUrl',
    'logoUrl',
    'name',
  ])
  expect(kept.databases).toEqual([])
  expect(
    // La web, con el logo de Open Garage y su icono (ADR-0027).
    kept.cached.filter(
      (path) => !/^\/(assets\/|index\.html|logo-open-garage\.png|icons\/icon-192\.png)/.test(path),
    ),
  ).toEqual([])
})

test('AC-002: con la contraseña temporal solo puede cambiarla', async ({ page, newAccount }) => {
  await page.goto('/')
  await signIn(page, newAccount)
  await expect(page.getByRole('heading', { name: 'Elige tu contraseña' })).toBeVisible()
  await page.goto('/')
  await expect(page).toHaveURL('/cuenta/contrasena')
  await expectAccessible(page)

  await page.getByLabel('Contraseña actual').fill(newAccount.password)
  await page.getByLabel('Contraseña nueva').fill('una frase larga inventada')
  await page.getByRole('button', { name: 'Cambiar la contraseña' }).click()
  await expect(page.getByRole('heading', { name: newAccount.workshop })).toBeVisible()
})

test('AC-201: tras cinco fallos dice cuánto hay que esperar', async ({ page, account }) => {
  await page.goto('/')
  const wrong = { ...account, password: 'esta no es la buena' }
  for (let attempt = 0; attempt < 5; attempt++) {
    await signIn(page, wrong)
    await expect(page.getByRole('alert')).toContainText('incorrectos')
    await expect(page.getByRole('button', { name: 'Entrar' })).toBeEnabled()
  }
  await signIn(page, account)
  await expect(page.getByRole('alert')).toContainText('Vuelve a probar en 1 minuto')
  await expect(page.getByLabel('Usuario')).toHaveValue(account.username)
})

test('AC-205: la sesión se cierra desde otro sitio y no se pierde lo escrito', async ({
  page,
  account,
}) => {
  await page.goto('/cuenta/contrasena')
  await signIn(page, account)
  await page.getByLabel('Contraseña actual').fill(account.password)
  await page.getByLabel('Contraseña nueva').fill('otra frase larga inventada')
  await page.context().clearCookies()
  await page.getByRole('button', { name: 'Cambiar la contraseña' }).click()

  const dialog = page.getByRole('dialog', { name: 'Tu sesión ha terminado' })
  await expect(dialog).toBeVisible()
  await expectAccessible(page)
  await page.keyboard.press('Escape')
  await expect(dialog).toBeVisible()
  await expect(dialog.getByLabel('Usuario')).toHaveValue(account.username)
  await dialog.getByLabel('Contraseña', { exact: true }).fill(account.password)
  await dialog.getByRole('button', { name: 'Entrar' }).click()

  await expect(dialog).toBeHidden()
  await page.getByRole('button', { name: 'Cambiar la contraseña' }).click()
  await expect(page.getByText('Contraseña cambiada')).toBeVisible()
})

test('AC-203: sin servidor lo dice, también al abrir la web', async ({ page, account }) => {
  await page.goto('/')
  await expect(page.getByLabel('Usuario')).toBeVisible()
  await page.evaluate(async () => void (await navigator.serviceWorker.ready))
  await page.context().setOffline(true)
  await signIn(page, account)
  await expect(page.getByRole('alert')).toContainText(UNREACHABLE)
  await page.reload()
  await expect(page.getByRole('alert')).toContainText(UNREACHABLE)
  await expectAccessible(page)
  await page.context().setOffline(false)
  await page.getByRole('button', { name: 'Volver a intentarlo' }).click()
  await expect(page.getByLabel('Usuario')).toBeVisible()
})

const RESTORING = {
  error: {
    code: 'service_unavailable',
    message: 'Se está restaurando una copia. Vuelve a intentarlo en unos minutos',
    details: { reason: 'restoring' },
  },
}
const CLOSED = { error: { code: 'unauthenticated', message: 'Sin sesión', details: {} } }

test('AC-306: mientras se restaura una copia lo dice, sin menú, y al terminar pide entrar', async ({
  page,
  account,
}) => {
  await page.clock.install()
  await page.goto('/')
  await signIn(page, account)
  await expect(page.getByRole('heading', { name: account.workshop })).toBeVisible()

  // Desde el navegador no se puede restaurar de verdad: la API contesta como entonces.
  await page.route('**/api/v1/**', (route) => route.fulfill({ status: 503, json: RESTORING }))
  await page.reload()
  await expect(page.getByRole('heading', { name: 'Se está restaurando una copia' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Menú' })).toHaveCount(0)
  await expectAccessible(page)
  await expectNoSideScroll(page)

  // Al terminar, restaurar ha cerrado todas las sesiones.
  await page.unroute('**/api/v1/**')
  await page.route('**/api/v1/sessions/current', (route) =>
    route.fulfill({ status: 401, json: CLOSED }),
  )
  await page.clock.fastForward(10_000)
  await expect(page.getByLabel('Usuario')).toBeVisible()
})

test('AC-401 y AC-403: accesibilidad de cada pantalla', async ({ page, account }) => {
  test.slow()
  await page.goto('/')
  await expect(page.getByLabel('Usuario')).toBeVisible()
  await expectAccessible(page)
  await signIn(page, account)
  await expect(page.getByRole('heading', { name: account.workshop })).toBeVisible()
  await expectAccessible(page)
  await page.getByRole('button', { name: 'Menú' }).click()
  await expectAccessible(page)
  await page.goto('/cuenta/contrasena')
  await expect(page.getByLabel('Contraseña nueva')).toBeVisible()
  await expectAccessible(page)
  await page.goto('/no-existe')
  await expect(page.getByRole('heading', { name: 'Esta página no existe' })).toBeVisible()
  await expectAccessible(page)
})

test('AC-402: solo con el teclado', async ({ page, account }) => {
  await page.goto('/')
  await page.getByLabel('Usuario').focus()
  await page.keyboard.type(account.username)
  await page.keyboard.press('Tab')
  await page.keyboard.type(account.password)
  await page.keyboard.press('Enter')
  await expect(page.getByRole('heading', { name: account.workshop })).toBeFocused()

  await page.keyboard.press('Tab')
  const menu = page.getByRole('button', { name: 'Menú' })
  await expect(menu).toBeFocused()
  await page.keyboard.press('Enter')
  await expect(page.getByRole('dialog')).toBeVisible()
  for (let step = 0; step < 6; step++) {
    await page.keyboard.press('Tab')
    // Fuera de la ventana solo puede estar en el propio navegador, nunca en la página de detrás.
    const isBehind = await page.evaluate(
      () => document.activeElement !== document.body && !document.activeElement?.closest('dialog'),
    )
    expect(isBehind).toBe(false)
  }
  await page.keyboard.press('Escape')
  await expect(page.getByRole('dialog')).toBeHidden()
  await expect(menu).toBeFocused()
})

test('AC-104: con textos largos en un móvil pequeño y la letra al doble', async ({ page }) => {
  const session = {
    account: { id: 'x', username: 'u'.repeat(32), role: 'user' },
    workshop: { id: 'x', name: 'T'.repeat(80) },
    must_change_password: false,
  }
  await page.route('**/api/v1/sessions/current', (route) => route.fulfill({ json: session }))
  await page.route('**/api/v1/vehicles?*', (route) =>
    route.fulfill({ json: { items: [], total: 0 } }),
  )
  // Los avisos de lo que caduca, que también pide el inicio.
  await page.route('**/api/v1/expiring-documents?*', (route) =>
    route.fulfill({ json: { items: [], total: 0 } }),
  )
  await page.setViewportSize({ width: 320, height: 640 })
  const enlarge = () => page.evaluate(() => (document.documentElement.style.fontSize = '200%'))

  await page.goto('/')
  await enlarge()
  await expect(page.getByRole('heading', { name: session.workshop.name })).toBeVisible()
  await expectNoSideScroll(page)
  await page.getByRole('button', { name: 'Menú' }).click()
  await expectNoSideScroll(page)
  await page.goto('/cuenta/contrasena')
  await enlarge()
  await expect(page.getByLabel('Contraseña nueva')).toBeVisible()
  await expectNoSideScroll(page)
})

test('AC-305: cabeceras de cada tipo de respuesta', async ({ page, request, baseURL }) => {
  test.skip(isDevServer(baseURL), 'Las pone nginx')
  await page.goto('/')
  const script = await page.locator('script[type=module]').getAttribute('src')
  const pageHeaders = (await request.get('/coches')).headers()
  const assetHeaders = (await request.get(script!)).headers()
  const apiHeaders = (await request.get('/api/v1/sessions/current')).headers()

  for (const headers of [pageHeaders, assetHeaders]) {
    expect(headers['content-security-policy']).toContain("default-src 'none'")
    expect(headers['content-security-policy']).toContain("script-src 'self'")
  }
  for (const headers of [pageHeaders, assetHeaders, apiHeaders]) {
    expect(headers['x-content-type-options']).toBe('nosniff')
    expect(headers['x-frame-options']).toBe('DENY')
    expect(headers['referrer-policy']).toBe('same-origin')
  }
  expect(pageHeaders['cache-control']).toBe('no-cache')
  expect(assetHeaders['cache-control']).toContain('immutable')
  expect(apiHeaders['cache-control']).toBe('no-store')
  expect(apiHeaders['content-security-policy']).toBeUndefined()
  expect((await request.get('/assets/no-existe.js')).status()).toBe(404)
})

test('AC-031: el manual se abre desde el menú, entero y sin la copia guardada', async ({
  page,
  account,
}) => {
  await page.goto('/')
  await signIn(page, account)
  await expect(page.getByRole('heading', { name: account.workshop })).toBeVisible()
  // Con la copia de la aplicación ya en marcha, que corta lo que tarda más de 5 segundos.
  await page.evaluate(async () => {
    await navigator.serviceWorker.ready
  })
  await page.reload()
  await page.getByRole('button', { name: 'Menú' }).click()
  const opened = page.context().waitForEvent('response', (r) => r.url().endsWith('.pdf'))
  await page.getByRole('link', { name: 'Manual de uso' }).click()
  const response = await opened
  expect(response.fromServiceWorker()).toBe(false)
  expect(response.headers()['content-type']).toBe('application/pdf')
  await expect(page.getByRole('dialog')).toBeVisible()

  const manual = await page.request.get(response.url())
  expect((await manual.body()).subarray(0, 5).toString()).toBe('%PDF-')
})

test('AC-601: la primera visita no descarga más de 300 KB', async ({ page, baseURL }) => {
  test.skip(isDevServer(baseURL), 'El de desarrollo no comprime')
  let bytes = 0
  page.on('requestfinished', async (request) => {
    const { responseBodySize, responseHeadersSize } = await request.sizes()
    bytes += responseBodySize + responseHeadersSize
  })
  await page.goto('/')
  await expect(page.getByLabel('Usuario')).toBeVisible()
  await page.waitForLoadState('networkidle')
  expect(bytes).toBeGreaterThan(50_000)
  expect(bytes).toBeLessThan(300_000)
})
