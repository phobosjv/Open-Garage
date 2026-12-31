/**
 * Las capturas del manual de administración, con la cuenta que administra la instalación de prueba. Los
 * números son los de docs/manual/administracion.html.
 */

import { expect, succeed, test as base } from '../e2e/support'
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
  await shoot(page, 'administracion', [
    row('Talleres'),
    row('Copias de seguridad'),
    row('Nombre y logo'),
    row('Manual de administración'),
  ])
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

test('las copias de seguridad', async ({ page, admin }) => {
  // Una hecha a mano, para que se vean dos orígenes. La pantalla avisa al terminar.
  await succeed(admin.post('/api/v1/backups'))
  await page.goto('/administracion/copias')
  const list = page.getByRole('listitem')
  await expect(list.filter({ hasText: 'Hecha a mano' }).first()).toBeVisible({ timeout: 60_000 })
  const restore = button(page, 'Restaurar').first()
  const status = page.locator('dl').first()
  await shoot(page, 'copias', [status, button(page, 'Hacer una copia ahora'), restore])

  const label = await list.first().getByRole('paragraph').first().textContent()
  await restore.click()
  const dialog = page.getByRole('dialog')
  const [date, password] = [
    dialog.getByLabel('Fecha y hora de la copia'),
    dialog.getByLabel('Tu contraseña'),
  ]
  await date.fill(label!)
  await password.fill('una frase inventada')
  await shoot(page, 'restaurar', [date, password])
})

test('exportar e importar', async ({ page }) => {
  await page.goto('/administracion/copias')
  await button(page, 'Exportar').first().click()
  await expect(page.getByRole('status').filter({ hasText: 'Exportación pedida' })).toBeVisible()
  // Ha terminado cuando la pantalla deja de decir que hay algo en marcha.
  const running = page.getByRole('status').filter({ has: page.getByRole('list') })
  await expect(running).toHaveCount(0, { timeout: 60_000 })
  const download = link(page, 'Descargar')
  await expect(download).toBeVisible()
  const choose = page.getByText('Elegir el fichero', { exact: true })
  await choose.scrollIntoViewIfNeeded()
  await shoot(page, 'exportar', [button(page, 'Exportar').last(), download, choose])
})

/** Una Storage Box inventada, como la del manual. */
const HOST = 'u123456.your-storagebox.de'
const MADE_UP_KEY =
  'ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIEBBQkNERUZHSElKS0xNTk9QUVJTVFVWV1hZWltcXV5f'

test('conectar un destino', async ({ page }) => {
  await page.goto('/administracion/copias')
  await button(page, 'Conectar un destino').click()
  const dialog = page.getByRole('dialog')
  const field = (name: string) => dialog.getByLabel(name, { exact: true })
  await dialog.getByRole('radio', { name: 'SFTP' }).check()
  await field('Servidor').fill(HOST)
  await field('Puerto').fill('23')
  await field('Usuario').fill('u123456')
  await field('Contraseña').fill('una frase inventada')
  await field('Huella del servidor').fill(`[${HOST}]:23 ${MADE_UP_KEY}`)
  const kind = dialog.getByRole('group', { name: 'Tipo' })
  await kind.evaluate((group) => group.scrollIntoView())
  await shoot(page, 'destino-conectar', [kind, field('Servidor')])
  await button(dialog, 'Cancelar').click()
})

/**
 * Con un destino conectado. La pantalla es la de verdad; lo que dice el servidor del destino, no: sin una
 * Storage Box de verdad, se cambia en la respuesta. Las copias de allí son las del servidor, sin las
 * traídas, que no se suben.
 */
test('el destino', async ({ page, admin }) => {
  const { items } = (await (await succeed(admin.get('/api/v1/backups'))).json()) as {
    items: { id: string }[]
  }
  const destination = {
    connected: true,
    kind: 'sftp',
    host: HOST,
    path: '',
    folder: 'open-garage-exportaciones',
    last_upload_at: new Date().toISOString(),
    last_failure_at: null,
    last_failure_reason: null,
    remote_backups: items.map(({ id }) => id).filter((id) => !id.endsWith('-drive')),
  }
  await page.route('**/api/v1/backup-status', async (route) => {
    const status = (await (await route.fetch()).json()) as object
    await route.fulfill({ json: { ...status, destination } })
  })
  await page.goto('/administracion/copias')
  const heading = page.getByRole('heading', { name: 'Fuera del servidor' })
  const section = page.locator('section').filter({ has: heading })
  await expect(button(section, 'Traer al servidor').first()).toBeVisible()
  await heading.evaluate((title) => title.scrollIntoView())
  await shoot(page, 'destino', [
    section.locator('dl'),
    button(section, 'Subir ahora'),
    button(section, 'Traer al servidor').first(),
  ])
})

/** Sin logo propio: sale el de Open Garage, el que verá quien acaba de instalarla. */
test('el nombre y el logo', async ({ page }) => {
  await page.goto('/administracion/nombre-y-logo')
  await expect(page.getByLabel('Poner otro logo')).toBeAttached()
  // Los botones quedan donde el manual corta la captura: los cuenta el texto.
  await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight))
  await shoot(page, 'nombre-y-logo', [
    page.getByLabel('Nombre de la aplicación'),
    page.getByRole('figure', { name: 'Al entrar' }),
  ])
})
