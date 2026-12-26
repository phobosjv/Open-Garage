/** Lo que comparten las capturas de los dos manuales: números amarillos y dónde se guardan. */

import { fileURLToPath } from 'node:url'

import type { Browser, BrowserContextOptions, Locator, Page } from '@playwright/test'

import { expect } from '../e2e/support'

const FOLDER = new URL('../../docs/manual/generado/', import.meta.url)

export const button = (place: Page | Locator, name: string) => place.getByRole('button', { name })
export const link = (place: Page | Locator, name: string) => place.getByRole('link', { name })

/** Guarda en esa carpeta lo que se ve, con un número en cada cosa que se explica. */
export const shootInto =
  (folder: string) =>
  async (page: Page, name: string, marked: readonly Locator[] = []) => {
    await page.evaluate(() => document.fonts.ready)
    await clearScreen(page)
    for (const [index, target] of marked.entries()) {
      await expect(target).toBeInViewport()
      await target.evaluate(addMark, String(index + 1))
    }
    const path = fileURLToPath(new URL(`${folder}/${name}.png`, FOLDER))
    await page.screenshot({ path, animations: 'disabled', caret: 'hide' })
  }

/** Las capturas usan la dirección de este equipo, que una invitación no lleva: se hace pasar por esta. */
export const ADDRESS = 'https://taller.ejemplo'

/** Una pestaña en la que la instalación de prueba responde en esa dirección. */
export async function openWithAddress(browser: Browser, options: BrowserContextOptions) {
  const page = await browser.newPage(options)
  await page.route(`${ADDRESS}/**`, async (route) => {
    const url = route.request().url().replace(ADDRESS, options.baseURL!)
    await route.fulfill({ response: await route.fetch({ url }) })
  })
  return page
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
