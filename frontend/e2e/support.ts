import { randomUUID } from 'node:crypto'

import AxeBuilder from '@axe-core/playwright'
import {
  test as base,
  expect,
  type APIRequestContext,
  type APIResponse,
  type Locator,
  type Page,
  type PlaywrightWorkerArgs,
} from '@playwright/test'

export interface Account {
  username: string
  password: string
  workshop: string
}

interface TestFixtures {
  /** Una cuenta recién creada, con su propio taller y su contraseña definitiva. */
  account: Account
  /** La API con la sesión de esa cuenta, para preparar sus datos. */
  own: APIRequestContext
  /** La API con la sesión de otro taller. */
  neighbour: APIRequestContext
  /** Otra igual, con la temporal sin cambiar. */
  newAccount: Account
  ready: Ready
}

interface Ready {
  account: Account
  own: APIRequestContext
}

interface WorkerFixtures {
  /** La API, con la sesión de quien administra la instalación de prueba. */
  admin: APIRequestContext
}

export const test = base.extend<TestFixtures, WorkerFixtures>({
  admin: [
    async ({ playwright }, use, workerInfo) => {
      const { baseURL } = workerInfo.project.use
      const admin = await playwright.request.newContext({ baseURL })
      const { E2E_USERNAME: username, E2E_PASSWORD: password } = process.env
      if (!username || !password) throw new Error('Faltan E2E_USERNAME y E2E_PASSWORD')
      await succeed(admin.post('/api/v1/sessions', { data: { username, password } }))
      await use(admin)
      await admin.dispose()
    },
    { scope: 'worker' },
  ],

  newAccount: async ({ admin }, use) => {
    await use(await createAccount(admin))
  },

  ready: async ({ admin, playwright, baseURL }, use) => {
    const ready = await openWorkshop(admin, playwright, baseURL)
    await use(ready)
    await ready.own.dispose()
  },

  neighbour: async ({ admin, playwright, baseURL }, use) => {
    const { own } = await openWorkshop(admin, playwright, baseURL)
    await use(own)
    await own.dispose()
  },

  account: async ({ ready }, use) => use(ready.account),
  own: async ({ ready }, use) => use(ready.own),

  // En cada prueba, también: no pide nada a otros sitios (AC-303) y no se queja la política de
  // contenido (AC-305).
  page: async ({ page, baseURL, browserName }, use) => {
    const foreign: string[] = []
    const blocked: string[] = []
    page.context().on('request', (request) => {
      const { origin, protocol } = new URL(request.url())
      if (protocol.startsWith('http') && origin !== new URL(baseURL!).origin) foreign.push(origin)
    })
    page.on('console', (message) => {
      if (message.text().includes('Content Security Policy')) blocked.push(message.text())
    })
    await use(page)
    expect(foreign, 'peticiones a otros sitios').toEqual([])
    const own = browserName === 'webkit' ? (captures.get(page) ?? 0) : 0
    expect(blocked.slice(own), 'contenido no permitido').toEqual([])
  },
})

export { expect }

const captures = new WeakMap<Page, number>()

/**
 * Lo que se ve de un elemento. En el navegador del iPhone, Playwright mete un estilo suyo en cada
 * captura y la política de contenido lo rechaza: ese aviso, uno por captura, no es de la web.
 */
export async function capture(target: Locator): Promise<Buffer> {
  const page = target.page()
  captures.set(page, (captures.get(page) ?? 0) + 1)
  return target.screenshot()
}

export async function succeed(pending: Promise<APIResponse>): Promise<APIResponse> {
  const response = await pending
  expect(response.ok(), `${response.url()} respondió ${response.status()}`).toBe(true)
  return response
}

/** Un taller nuevo, con la contraseña de su responsable ya cambiada y su sesión abierta. */
async function openWorkshop(
  admin: APIRequestContext,
  playwright: PlaywrightWorkerArgs['playwright'],
  baseURL: string | undefined,
): Promise<Ready> {
  const created = await createAccount(admin)
  const password = `una frase inventada ${randomUUID()}`
  const own = await playwright.request.newContext({ baseURL })
  const { username, password: temporary } = created
  await succeed(own.post('/api/v1/sessions', { data: { username, password: temporary } }))
  const change = { current_password: temporary, new_password: password }
  await succeed(own.put('/api/v1/accounts/me/password', { data: change }))
  return { account: { ...created, password }, own }
}

async function createAccount(admin: APIRequestContext): Promise<Account> {
  const mark = randomUUID().slice(0, 8)
  const data = { name: `Taller ${mark}`, owner_username: `prueba-${mark}` }
  const created = await (await succeed(admin.post('/api/v1/workshops', { data }))).json()
  return {
    username: created.owner.username,
    password: created.temporary_password,
    workshop: created.workshop.name,
  }
}

interface Model {
  id: string
  year_from: number
  year_to: number | null
}

/** El primer modelo con esas palabras que cumpla `fits`. Los de la lista de partida están siempre. */
export async function findModel(
  own: APIRequestContext,
  q: string,
  fits: (model: Model) => boolean = () => true,
): Promise<Model> {
  const found = await succeed(own.get('/api/v1/vehicle-models', { params: { q, limit: 100 } }))
  const { items } = (await found.json()) as { items: Model[] }
  return items.find(fits)!
}

export async function addVehicle(
  own: APIRequestContext,
  alias: string,
  data: Record<string, unknown> = {},
): Promise<{ id: string; model: Model }> {
  const { id: model_id } = await findModel(own, 'seat ibiza')
  const body = { data: { alias, model_id, ...data } }
  return (await succeed(own.post('/api/v1/vehicles', body))).json()
}

/**
 * Un modelo de 60 letras sin espacios (AC-104). Los modelos son de todos: con una marca que no busca
 * ninguna otra prueba, y algo al azar en el nombre, a nadie más le sale.
 */
export async function addLongModel(own: APIRequestContext) {
  const mark = randomUUID().slice(0, 8)
  const data = {
    kind: 'car',
    brand: 'Pegaso',
    name: `Z102berlinetaconcarroceríadealuminio${mark}`.padEnd(60, 'x'),
    year_from: 1999,
    fuel: 'diesel',
    engine_code: `E2E${mark}`,
  }
  const created = await succeed(own.post('/api/v1/vehicle-models', { data }))
  return { ...data, id: ((await created.json()) as { id: string }).id }
}

export async function signIn(page: Page, { username, password }: Account) {
  await page.getByLabel('Usuario').fill(username)
  await page.getByLabel('Contraseña', { exact: true }).fill(password)
  await page.getByRole('button', { name: 'Entrar' }).click()
}

/** WCAG 2.1 A y AA, en claro y en oscuro (AC-401), y tamaño de lo que se toca (AC-403). */
export async function expectAccessible(page: Page) {
  for (const colorScheme of ['light', 'dark'] as const) {
    await page.emulateMedia({ colorScheme })
    const tags = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']
    const { violations } = await new AxeBuilder({ page }).withTags(tags).analyze()
    const found = violations.map(({ id, nodes }) => `${id}: ${nodes.map((node) => node.html)}`)
    expect(found, `accesibilidad con colores ${colorScheme}`).toEqual([])
  }
  expect(await smallTargets(page), 'cosas pequeñas para el dedo').toEqual([])
  await expectNoSideScroll(page)
}

export async function expectNoSideScroll(page: Page) {
  const extra = await page.evaluate(() => {
    const { scrollWidth, clientWidth } = document.documentElement
    return scrollWidth - clientWidth
  })
  expect(extra, 'píxeles que se salen por el lado').toBe(0)
}

function smallTargets(page: Page): Promise<string[]> {
  return page.evaluate(() => {
    const targets = document.querySelectorAll<HTMLElement>(
      'a[href], button, input, select, textarea',
    )
    return [...targets]
      .map((target) => ({ target, box: target.getBoundingClientRect() }))
      .filter(({ box }) => box.width > 0 && (box.width < 44 || box.height < 44))
      .map(({ target, box }) => `${target.outerHTML.slice(0, 90)} ${box.width} × ${box.height}`)
  })
}

/** Otra persona del taller de `own`, sin ser responsable, con la contraseña ya cambiada. */
export async function addColleague(
  own: APIRequestContext,
  playwright: PlaywrightWorkerArgs['playwright'],
  baseURL: string | undefined,
): Promise<Omit<Account, 'workshop'>> {
  const username = `prueba-${randomUUID().slice(0, 8)}`
  const created = await succeed(own.post('/api/v1/accounts', { data: { username } }))
  const { temporary_password: temporary } = (await created.json()) as { temporary_password: string }
  const password = `una frase inventada ${randomUUID()}`
  const api = await playwright.request.newContext({ baseURL })
  await succeed(api.post('/api/v1/sessions', { data: { username, password: temporary } }))
  const change = { current_password: temporary, new_password: password }
  await succeed(api.put('/api/v1/accounts/me/password', { data: change }))
  await api.dispose()
  return { username, password }
}
