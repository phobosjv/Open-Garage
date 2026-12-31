import type { Page } from '@playwright/test'

import { expect, expectAccessible, signIn, test, type Account } from './support'

/** Quien administra la instalación de prueba. Que no lo sea nadie lo comprueba `support.ts`. */
const ADMIN: Account = {
  username: process.env.E2E_USERNAME ?? '',
  password: process.env.E2E_PASSWORD ?? '',
  workshop: '',
}
const STATUS = '/api/v1/system-status'
const STOPPED = 'No se están preparando los documentos: el servicio está parado desde el'

interface Status {
  disks: { state: string }[]
  services: { name: string; state: string }[]
}

/** Un dato de la pantalla, por su nombre exacto. */
const fact = (page: Page, name: string) =>
  page
    .locator('dt')
    .filter({ hasText: new RegExp(`^${name}$`) })
    .locator('xpath=../dd')

/**
 * La respuesta de verdad, con el worker parado. Los discos, bien: el equipo de las pruebas puede
 * tener poco espacio, y entonces saldría eso lo primero.
 */
async function withWorkerStopped(page: Page) {
  await page.route(`**${STATUS}`, async (route) => {
    const response = await route.fetch()
    const status = (await response.json()) as Status
    status.disks = status.disks.map((disk) => ({ ...disk, state: 'ok' }))
    status.services = status.services.map((service) =>
      service.name === 'worker' ? { ...service, state: 'stopped' } : service,
    )
    await route.fulfill({ response, json: status })
  })
}

test('AC-001: con la instalación de verdad, los dos servicios en marcha y la misma versión', async ({
  page,
}) => {
  await page.goto('/administracion/estado')
  await signIn(page, ADMIN)
  await expect(page.getByRole('heading', { name: 'Estado del sistema', level: 1 })).toBeVisible()
  for (const name of ['Espacio', 'Documentos por preparar', 'Servicios', 'Versión']) {
    await expect(page.getByRole('heading', { name, level: 2 })).toBeVisible()
  }
  // Los dos laten nada más arrancar, y después cada minuto (SYS-R003).
  await expect(fact(page, 'Preparar documentos')).toHaveText('En marcha')
  await expect(fact(page, 'Copias de seguridad')).toHaveText('En marcha')
  await expect(fact(page, 'Web')).toHaveText((await fact(page, 'Servidor').textContent()) ?? '')
  await expect(page.getByText('Base de datos al día.')).toBeVisible()
  await expectAccessible(page)
})

test('AC-402 y AC-404: el aviso del inicio lleva al estado, solo con el teclado', async ({
  page,
}) => {
  await withWorkerStopped(page)
  await page.goto('/')
  await signIn(page, ADMIN)
  await expect(page.getByRole('alert')).toContainText(STOPPED)
  await expectAccessible(page)

  await page.getByRole('link', { name: 'Ver el estado del sistema' }).focus()
  await page.keyboard.press('Enter')
  await expect(page.getByRole('heading', { name: 'Estado del sistema', level: 1 })).toBeVisible()
  await expect(page.getByRole('alert').first()).toContainText(STOPPED)
  await expectAccessible(page)

  // Al volver a mirar, lo que se ve se queda, y el teclado sigue en el botón.
  const again = page.getByRole('button', { name: 'Volver a mirar' })
  await again.focus()
  await page.keyboard.press('Enter')
  await expect(again).toBeFocused()
  await expect(fact(page, 'Preparar documentos')).toContainText('Parado desde el')
})
