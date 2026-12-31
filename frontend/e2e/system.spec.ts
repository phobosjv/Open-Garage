import { randomUUID } from 'node:crypto'

import type { Page } from '@playwright/test'

import { expect, expectAccessible, signIn, succeed, test, type Account } from './support'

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

  // Al volver a mirar, lo que se ve se queda, y el teclado sigue en el botón. Se espera a que llegue
  // la respuesta: lo de antes ya está en pantalla, y la prueba acabaría con la petición a medias.
  const again = page.getByRole('button', { name: 'Volver a mirar' })
  await again.focus()
  const looked = page.waitForResponse((response) => response.url().endsWith(STATUS))
  await page.keyboard.press('Enter')
  await looked
  await expect(again).toBeFocused()
  await expect(fact(page, 'Preparar documentos')).toContainText('Parado desde el')
})

test('AC-405 y AC-404: el registro, con nombres largos, cabe en un móvil de 390 px', async ({
  page,
  admin,
}) => {
  const mark = randomUUID().slice(0, 8)
  // Sin espacios: es lo peor para que quepa, porque no se puede partir por ningún sitio.
  const workshop = `Tallerdereparacióndevehículosclásicos${mark}`.padEnd(60, 'o')
  const owner_username = `prueba-${mark}`
  await succeed(admin.post('/api/v1/workshops', { data: { name: workshop, owner_username } }))
  // Los modelos son de todos: con una marca que no busca ninguna otra prueba, a nadie más le sale.
  const model = {
    kind: 'car',
    brand: 'Pegaso',
    name: `Z102berlinetaconcarroceríadealuminio${mark}`.padEnd(60, 'x'),
    year_from: 1999,
    fuel: 'diesel',
    engine_code: `E2E${mark}`,
  }
  const created = await (
    await succeed(admin.post('/api/v1/vehicle-models', { data: model }))
  ).json()
  await succeed(admin.patch(`/api/v1/vehicle-models/${created.id}`, { data: { year_to: 2002 } }))

  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/administracion/registro')
  await signIn(page, ADMIN)
  await expect(page.getByText(`Creó el taller «${workshop}»`)).toBeVisible()
  await expect(
    page.getByText(`Corrigió el modelo «Pegaso ${model.name}, 1999 a 2002»`),
  ).toBeVisible()
  await expectAccessible(page)
})
