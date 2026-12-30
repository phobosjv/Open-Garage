import type { Page } from '@playwright/test'

import { expect, expectAccessible, signIn, test, type Account } from './support'

/** Quien administra la instalación de prueba. Que no lo sea nadie lo comprueba `support.ts`. */
const ADMIN: Account = {
  username: process.env.E2E_USERNAME ?? '',
  password: process.env.E2E_PASSWORD ?? '',
  workshop: '',
}
/** Lo que tarda `copias` en verlo, más lo que tarda la pantalla en volver a preguntar, con margen. */
const BACKUP_TAKES = { timeout: 90_000 }

// Uno detrás de otro: una copia importada, o hecha a mano, cambia cuál es la primera de la lista.
test.describe.configure({ mode: 'serial' })

async function openBackups(page: Page) {
  await page.goto('/administracion/copias')
  await signIn(page, ADMIN)
  await expect(page.getByRole('heading', { name: 'Copias de seguridad' })).toBeVisible()
}

/** La primera de la lista, con su fecha y su origen. Los encargos en marcha también son una lista. */
const firstBackup = (page: Page) =>
  page
    .locator('section')
    .filter({ has: page.getByRole('heading', { name: 'Copias del servidor' }) })
    .getByRole('listitem')
    .first()

test('AC-003 y AC-403: hace una copia ahora, la ve avanzar y, al terminar, encabeza la lista', async ({
  page,
}) => {
  test.slow()
  await openBackups(page)
  await page.getByRole('button', { name: 'Hacer una copia ahora' }).click()
  await expect(page.getByRole('status').filter({ hasText: 'Copia pedida' })).toBeFocused()
  const progress = page.getByRole('status').filter({ has: page.getByRole('list') })
  await expect(progress).toContainText('Hacer una copia')

  // Sin recargar: la pantalla pregunta sola mientras hay encargos.
  await expect(progress).toHaveCount(0, BACKUP_TAKES)
  await expect(firstBackup(page)).toContainText('Hecha a mano')
  const label = await firstBackup(page).getByRole('paragraph').first().textContent()
  await expect(page.getByText(`${label},`)).toBeVisible()
  await expect(page.getByRole('button', { name: 'Hacer una copia ahora' })).toBeEnabled()
})

test('AC-402 y AC-404: la ventana de restaurar, solo con el teclado', async ({ page }) => {
  await openBackups(page)
  const restore = page.getByRole('button', { name: 'Restaurar' }).first()
  await expect(restore).toBeVisible(BACKUP_TAKES)
  await expectAccessible(page)

  await restore.focus()
  await page.keyboard.press('Enter')
  const dialog = page.getByRole('dialog', { name: 'Restaurar una copia' })
  await expect(dialog).toContainText('todos los talleres')
  const date = dialog.getByLabel('Fecha y hora de la copia')
  await expect(date).toBeFocused()

  // Una fecha que no es la de la copia no gasta un intento de contraseña.
  await page.keyboard.type('2000-01-01 00:00')
  await page.keyboard.press('Tab')
  await expect(dialog.getByLabel('Tu contraseña')).toBeFocused()
  await page.keyboard.type('una frase inventada')
  await page.keyboard.press('Enter')
  await expect(dialog).toContainText('Escribe la fecha y la hora de la copia')
  await expect(date).toBeFocused()
  await expect(date).toHaveAttribute('aria-invalid', 'true')
  await expectAccessible(page)

  await page.keyboard.press('Escape')
  await expect(dialog).toHaveCount(0)
  await expect(restore).toBeFocused()
})

test('AC-402: la fecha no se puede pegar', async ({ page, browserName }) => {
  test.skip(browserName !== 'chromium', 'Los demás no dejan escribir en el portapapeles')
  await page.context().grantPermissions(['clipboard-read', 'clipboard-write'])
  await openBackups(page)
  const label = await firstBackup(page).getByRole('paragraph').first().textContent()
  await page.evaluate((text) => navigator.clipboard.writeText(text!), label)
  await page.getByRole('button', { name: 'Restaurar' }).first().click()
  const date = page.getByRole('dialog').getByLabel('Fecha y hora de la copia')
  await expect(date).toBeFocused()
  await page.keyboard.press('ControlOrMeta+V')
  await expect(date).toHaveValue('')
  await page.keyboard.type(label!)
  await expect(date).toHaveValue(label!)
})

test('AC-405, AC-406 y AC-404: exporta una copia, la descarga y la vuelve a importar', async ({
  page,
}, testInfo) => {
  test.skip(
    testInfo.project.name !== 'ordenador',
    'Una importación cada vez: la instalación es una',
  )
  test.setTimeout(240_000)
  await openBackups(page)
  const key = page
    .getByText('Clave de cifrado', { exact: true })
    .locator('xpath=following-sibling::dd')
  test.skip((await key.textContent())?.startsWith('Falta') ?? true, 'Sin clave no se exporta')

  await page.getByRole('button', { name: 'Exportar' }).first().click()
  await expect(page.getByRole('status').filter({ hasText: 'Exportación pedida' })).toBeFocused()
  const download = page.getByRole('link', { name: 'Descargar' })
  // Puede quedar la de antes: la nueva llega cuando ya no hay nada en marcha.
  const progress = page.getByRole('status').filter({ has: page.getByRole('list') })
  await expect(progress).toHaveCount(0, BACKUP_TAKES)
  await expect(download).toBeVisible()
  await expectAccessible(page)
  const [file] = await Promise.all([page.waitForEvent('download'), download.click()])
  expect(file.suggestedFilename()).toMatch(/^open-garage-\d{4}-\d\d-\d\d-\d{4}\.tar\.bin$/)

  const imported = page.getByRole('listitem').filter({ hasText: 'Importada' })
  const before = await imported.count()
  await page.getByLabel('Elegir el fichero').setInputFiles(await file.path())
  await expect(page.getByRole('status').filter({ hasText: 'Copia subida' })).toBeFocused(
    BACKUP_TAKES,
  )
  await expect(progress).toHaveCount(0, BACKUP_TAKES)
  await expect(imported).toHaveCount(before + 1)
  await expect(firstBackup(page)).toContainText('Importada')
})

/** Acaba en `.invalid`, que no existe nunca (RFC 2606): la prueba no llega a ningún servidor. */
const NOWHERE = 'copias.invalid'
/** Una clave inventada, con la forma de una ed25519: no es la de ningún servidor. */
const MADE_UP_KEY =
  'ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIAABAgMEBQYHCAkKCwwNDg8QERITFBUWFxgZGhscHR4f'

test('AC-407 y AC-404: conecta un destino que no existe y ve por qué no vale', async ({
  page,
}, testInfo) => {
  test.skip(testInfo.project.name !== 'ordenador', 'Un destino probándose cada vez')
  test.slow()
  await openBackups(page)
  const read = (name: string) =>
    page.getByText(name, { exact: true }).locator('xpath=following-sibling::dd')
  test.skip((await read('Clave de cifrado').textContent())?.startsWith('Falta') ?? true)
  test.skip((await read('Destino').textContent()) !== 'Sin conectar', 'Ya hay un destino')

  const connect = page.getByRole('button', { name: 'Conectar un destino' })
  await connect.click()
  const dialog = page.getByRole('dialog', { name: 'Conectar un destino' })
  await dialog.getByRole('radio', { name: 'SFTP' }).check()
  await dialog.getByLabel('Servidor', { exact: true }).fill(NOWHERE)
  await dialog.getByLabel('Usuario', { exact: true }).fill('taller')
  await dialog.getByLabel('Contraseña', { exact: true }).fill('una frase inventada')
  await dialog.getByLabel('Huella del servidor').fill(`${NOWHERE} ${MADE_UP_KEY}`)
  await expectAccessible(page)
  await dialog.getByRole('button', { name: 'Guardar y probar' }).click()

  await expect(page.getByRole('status').filter({ hasText: 'Datos guardados' })).toBeFocused()
  await expect(dialog).toHaveCount(0)
  const progress = page.getByRole('status').filter({ has: page.getByRole('list') })
  await expect(progress).toContainText('Probar el destino')
  await expect(connect).toBeDisabled()
  await expect(progress).toHaveCount(0, BACKUP_TAKES)
  await expect(
    page.getByText(/falló al probar el destino\. No se pudo llegar al destino/),
  ).toBeVisible()
  await expect(read('Destino')).toHaveText('Sin conectar')
  await expect(connect).toBeEnabled()
})
