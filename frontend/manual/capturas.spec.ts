/**
 * Las capturas del manual. Los números amarillos son los de la explicación que va al lado: si se
 * cambia el orden aquí, se cambia también en docs/manual/manual.html.
 */

import { fileURLToPath } from 'node:url'

import type { Locator, Page } from '@playwright/test'

import { expect, signIn, test as base } from '../e2e/support'
import { addColleagues, choosePassword, fillWorkshop, openWorkshop } from './datos'
import { drawCar, drawGuide } from './dibujos'

const FOLDER = fileURLToPath(new URL('../../docs/manual/generado/capturas/', import.meta.url))

interface Workshop extends Awaited<ReturnType<typeof fillWorkshop>> {
  signedIn: { cookies: []; origins: [] }
  /** El usuario de la cuenta que se añade delante de la cámara. */
  newcomer: string
}

const test = base.extend<object, { workshop: Workshop }>({
  workshop: [
    async ({ admin, browser, playwright }, deliver, { project }) => {
      const newDevice = () => playwright.request.newContext({ baseURL: project.use.baseURL })
      const own = await newDevice()
      const owner = await openWorkshop(admin)
      await choosePassword(own, owner)
      await addColleagues(own, owner, newDevice)
      const filled = await fillWorkshop(own, browser)
      const signedIn = (await own.storageState()) as Workshop['signedIn']
      const newcomer = owner.username.replace('marta', 'nico')
      await deliver({ ...filled, signedIn, newcomer })
      await own.dispose()
    },
    { scope: 'worker', timeout: 120_000 },
  ],
  storageState: async ({ workshop }, deliver) => deliver(workshop.signedIn),
})

/** Guarda lo que se ve, con un número en cada cosa que se explica. */
async function shoot(page: Page, name: string, marked: readonly Locator[] = []) {
  await page.evaluate(() => document.fonts.ready)
  await clearScreen(page)
  for (const [index, target] of marked.entries()) {
    await expect(target).toBeInViewport()
    await target.evaluate(addMark, String(index + 1))
  }
  await page.screenshot({ path: `${FOLDER}${name}.png`, animations: 'disabled', caret: 'hide' })
}

/** Sin los números de la captura anterior, y sin nada elegido ni señalado. */
async function clearScreen(page: Page) {
  await page.mouse.move(0, 0)
  await page.evaluate(() => {
    document.querySelectorAll('[data-mark]').forEach((mark) => mark.remove())
    if (document.activeElement instanceof HTMLElement) document.activeElement.blur()
  })
}

function addMark(target: Element, number: string) {
  const { left, top, bottom, width } = target.getBoundingClientRect()
  // Un icono se taparía: su número va debajo, o encima si está al pie de la pantalla.
  const isIcon = width < 50
  const beside = bottom + 24 > window.innerHeight ? top - 24 : bottom - 5
  const mark = document.createElement('span')
  mark.dataset.mark = number
  mark.textContent = number
  Object.assign(mark.style, {
    position: 'fixed',
    zIndex: '9',
    left: `${isIcon ? left + width / 2 - 14 : Math.max(3, left - 12)}px`,
    top: `${isIcon ? beside : Math.max(3, top - 12)}px`,
    width: '28px',
    height: '28px',
    border: '2px solid #16232d',
    borderRadius: '50%',
    background: '#ffe14d',
    color: '#16232d',
    font: "600 17px/24px 'Barlow'",
    textAlign: 'center',
  })
  // Una ventana abierta tapa todo lo que no esté dentro de ella.
  ;(target.closest('dialog') ?? document.body).append(mark)
}

const button = (place: Page | Locator, name: string) => place.getByRole('button', { name })
const link = (place: Page | Locator, name: string) => place.getByRole('link', { name })
const title = (page: Page, name: string) => page.getByRole('heading', { name, exact: true })

test.describe('sin haber entrado', () => {
  test.use({ storageState: undefined })

  test('entrar', async ({ page, newAccount }) => {
    await page.goto('/')
    await page.getByLabel('Usuario').fill('marta')
    await page.getByLabel('Contraseña', { exact: true }).fill('una frase inventada')
    await shoot(page, 'entrar', [
      page.getByLabel('Usuario'),
      page.getByLabel('Contraseña', { exact: true }),
      button(page, 'Ver la contraseña'),
    ])
    await signIn(page, newAccount)
    await expect(title(page, 'Elige tu contraseña')).toBeVisible()
    await shoot(page, 'contrasena', [page.getByLabel('Contraseña nueva')])
  })
})

test('el inicio', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByText('Ibiza rojo')).toBeVisible()
  await shoot(page, 'inicio', [
    button(page, 'Menú'),
    page.getByRole('searchbox'),
    link(page, 'Explorar por categorías'),
    page.getByText('Ibiza rojo'),
    link(page, 'Añadir coche'),
    link(page, 'Subir documento'),
  ])
})

test('inicio en un ordenador', async ({ browser, workshop, baseURL }) => {
  const viewport = { width: 1100, height: 520 }
  const options = { baseURL, viewport, storageState: workshop.signedIn, locale: 'es-ES' }
  const page = await browser.newPage({ ...options, isMobile: false, hasTouch: false })
  await page.goto('/')
  await expect(page.getByText('Ibiza rojo')).toBeVisible()
  await shoot(page, 'inicio-ordenador')
  await page.close()
})

test('la ficha de un coche', async ({ page, workshop }) => {
  await page.goto(`/coches/${workshop.carId}`)
  await expect(page.getByText('Cambio de la correa')).toBeVisible()
  await shoot(page, 'coche', [button(page, 'Más opciones'), page.getByRole('searchbox')])
})

test('añadir un coche', async ({ page }) => {
  await page.goto('/coches/nuevo')
  await page.getByLabel('Alias').fill('Ibiza blanco')
  await shoot(page, 'coche-nuevo', [page.getByLabel('Alias'), button(page, 'Elige el modelo')])
  await button(page, 'Elige el modelo').click()
  const picker = page.getByRole('dialog')
  await picker.getByRole('searchbox').fill('ibiza ii')
  await picker.getByRole('searchbox').press('Enter')
  await expect(picker.getByRole('listitem').first()).toBeVisible()
  await shoot(page, 'modelo', [picker.getByRole('searchbox'), picker.getByRole('listitem').first()])
})

test('la foto de un coche', async ({ page, browser, workshop }) => {
  await page.goto('/coches')
  await page
    .getByRole('listitem')
    .filter({ hasText: workshop.noPhotoAlias })
    .getByRole('link', { name: 'Poner foto' })
    .click()
  const drawing = { color: '#7d8b94', shape: 'hatchback' } as const
  const photo = await drawCar(browser, drawing, { width: 900, height: 1200 })
  await page.getByLabel('Elegir una foto').setInputFiles(photo)
  await expect(title(page, 'Encuadra el coche')).toBeVisible()
  await expect(page.getByRole('application').locator('div')).toBeVisible()
  await shoot(page, 'foto-encuadre')
})

test('subir un documento', async ({ page, browser }) => {
  await page.goto('/documentos/subir')
  await expect(page.getByLabel('Elegir un fichero')).toBeAttached()
  await shoot(page, 'subir')
  await page.getByLabel('Elegir un fichero').setInputFiles(await drawGuide(browser))
  await page.getByLabel('Qué es').selectOption({ label: 'Guía' })
  await page.getByLabel('De qué trata').selectOption({ label: 'Motor, Distribución' })
  await shoot(page, 'subir-datos', [
    page.getByLabel('Título'),
    page.getByLabel('Qué es'),
    page.getByLabel('De qué trata'),
    button(page, 'Añadir coche'),
  ])
})

test('buscar', async ({ page }) => {
  await page.goto('/buscar')
  await page.getByRole('searchbox').fill('tensor')
  await page.getByRole('searchbox').press('Enter')
  const inside = page.getByRole('switch', { name: 'Buscar dentro de los documentos' })
  await inside.click()
  await expect(link(page, 'pág. 3').first()).toBeVisible()
  await shoot(page, 'buscar', [
    page.getByRole('searchbox'),
    button(page, 'Buscar para un coche'),
    inside,
    button(page, 'Filtrar'),
    link(page, 'pág. 3').first(),
  ])
})

test('explorar', async ({ page }) => {
  await page.goto('/explorar')
  await expect(link(page, 'Frenos 3 documentos')).toBeVisible()
  await shoot(page, 'explorar', [
    page.getByText('Todos', { exact: true }),
    link(page, 'Frenos 3 documentos'),
  ])
})

test('la ficha de un documento', async ({ page, workshop }) => {
  await page.goto(`/documentos/${workshop.guideId}`)
  await expect(link(page, 'Abrir')).toBeVisible()
  await expect(page.getByText('La tuerca del tensor')).toBeAttached()
  await shoot(page, 'documento', [
    link(page, 'Corregir datos'),
    button(page, 'Más opciones'),
    link(page, 'Abrir'),
    link(page, 'Descargar'),
  ])
  await button(page, 'Más opciones').click()
  await button(page.getByRole('dialog'), 'Compartir').click()
  await expect(page.getByRole('dialog').getByText('Podrán abrirlo')).toBeVisible()
  await shoot(page, 'compartir')
})

test('el visor', async ({ page, workshop }) => {
  await page.goto(`/documentos/${workshop.guideId}`)
  await link(page, 'Abrir').click()
  await expect(page.getByText('Orden de trabajo')).toBeVisible()
  await shoot(page, 'visor', [
    button(page, 'Buscar en este documento'),
    button(page, 'Anotaciones'),
    button(page, 'Más opciones'),
    page.getByRole('textbox', { name: 'Página' }),
    button(page, 'Ampliar'),
  ])
})

test('lo que se hace desde el visor', async ({ page, workshop }) => {
  await page.goto(`/documentos/${workshop.guideId}/ver`)
  await expect(page.getByText('Orden de trabajo')).toBeVisible()
  await button(page, 'Anotaciones').click()
  await expect(page.getByText('La tuerca del tensor estaba')).toBeVisible()
  await shoot(page, 'anotaciones')
  await button(page.getByRole('dialog'), 'Cerrar').click()
  await button(page, 'Buscar en este documento').click()
  const finder = page.getByRole('dialog')
  await finder.getByRole('searchbox').fill('tensor')
  await finder.getByRole('searchbox').press('Enter')
  await expect(finder.getByText(/resultados/).first()).toBeVisible()
  await shoot(page, 'visor-buscar')
})

test('la papelera', async ({ page }) => {
  await page.goto('/explorar')
  await link(page, 'Frenos 3 documentos').click()
  await link(page, 'Purgado del circuito').click()
  await button(page, 'Más opciones').click()
  await button(page, 'Enviar a la papelera').click()
  await link(page, 'Ver la papelera').click()
  await expect(button(page, 'Recuperar')).toBeVisible()
  await shoot(page, 'papelera', [button(page, 'Recuperar'), button(page, 'Eliminar para siempre')])
})

test('las cuentas del taller', async ({ page }) => {
  await page.goto('/cuentas')
  const lola = page.getByRole('listitem').filter({ hasText: 'lola' })
  await shoot(page, 'cuentas', [
    button(lola, 'Restablecer contraseña'),
    button(lola, 'Desactivar'),
    link(page, 'Añadir cuenta'),
  ])
})

/** Las capturas usan la dirección de este equipo, que una invitación no lleva: se hace pasar por esta. */
const ADDRESS = 'https://taller.ejemplo'

test('añadir una cuenta', async ({ browser, workshop, baseURL }, { project }) => {
  const page = await browser.newPage({ ...project.use, storageState: workshop.signedIn })
  await page.route(`${ADDRESS}/**`, async (route) => {
    const url = route.request().url().replace(ADDRESS, baseURL!)
    await route.fulfill({ response: await route.fetch({ url }) })
  })
  await page.goto(`${ADDRESS}/cuentas/nueva`)
  await page.getByLabel('Usuario').fill(workshop.newcomer)
  await shoot(page, 'cuenta-nueva', [
    page.getByLabel('Usuario'),
    page.getByRole('radio', { name: 'Usar el taller' }),
  ])
  await button(page, 'Crear cuenta').click()
  await expect(page.getByText(ADDRESS)).toBeVisible()
  await shoot(page, 'invitacion', [button(page, 'Copiar')])
  await page.close()
})
