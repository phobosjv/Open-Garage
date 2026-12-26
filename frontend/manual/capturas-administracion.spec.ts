/**
 * Las capturas del manual de administración, con la cuenta que administra la instalación de prueba. Los
 * números son los de docs/manual/administracion.html.
 */

import { expect, test as base } from '../e2e/support'
import { ADDRESS, button, link, openWithAddress, shootInto } from './captura'
import { openWorkshop } from './datos'

const shoot = shootInto('administracion')

const test = base.extend<object, { workshop: string; newcomer: string }>({
  workshop: [
    async ({ admin }, deliver) => deliver((await openWorkshop(admin, 'Paco')).workshop),
    { scope: 'worker' },
  ],
  /** El taller que se crea delante de la cámara, con un número si esa instalación ya lo tiene. */
  newcomer: [
    async ({ workshop }, deliver) => deliver(workshop.replace('Taller de Paco', 'Motos Olga')),
    { scope: 'worker' },
  ],
  storageState: async ({ admin }, deliver) => deliver(await admin.storageState()),
})

test('lo que se puede administrar', async ({ page }) => {
  await page.goto('/administracion')
  const row = (name: string) => page.getByRole('listitem').filter({ has: link(page, name) })
  await shoot(page, 'administracion', [row('Talleres'), row('Manual de administración')])
})

test('crear un taller', async ({ browser, admin, newcomer }, { project }) => {
  const storageState = await admin.storageState()
  const page = await openWithAddress(browser, { ...project.use, storageState })
  await page.goto(`${ADDRESS}/administracion/talleres/nuevo`)
  const [name, owner] = [
    page.getByLabel('Nombre del taller'),
    page.getByLabel('Usuario de su responsable'),
  ]
  await name.fill(newcomer)
  await owner.fill(newcomer.replace('Motos ', '').replace(' ', '').toLowerCase())
  await shoot(page, 'taller-nuevo', [name, owner])
  await button(page, 'Crear taller').click()
  await expect(page.getByText(ADDRESS)).toBeVisible()
  await shoot(page, 'invitacion', [button(page, 'Copiar')])
  await page.close()
})

test('un taller', async ({ page, workshop }) => {
  await page.goto('/administracion/talleres')
  await page.getByRole('link', { name: workshop, exact: true }).click()
  await shoot(page, 'taller', [
    button(page, 'Más opciones'),
    button(page, 'Restablecer contraseña'),
  ])
})
