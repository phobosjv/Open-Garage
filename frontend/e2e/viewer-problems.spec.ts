import { randomUUID } from 'node:crypto'

import type { APIRequestContext } from '@playwright/test'

import { addDocument } from './documents'
import {
  aBook,
  addBook,
  anEvilBook,
  button,
  goTo,
  loading,
  locked,
  numbered,
  openViewer,
  pageNumber,
  sheet,
} from './pdfs'
import type { PickedFile } from './photos'
import { expect, expectAccessible, signIn, succeed, test } from './support'

/** Tan pesado que cada página se pide cuando se va a ella. */
async function addHeavyBook(own: APIRequestContext) {
  const file = aBook('pesado.pdf', { pages: numbered(20), weight: 200_000 })
  return (await addDocument(own, { title: 'Pesado', file })).id
}

/** Empieza como un PDF, pero no lo es. */
function anUnreadablePdf(): PickedFile {
  const buffer = Buffer.from(`%PDF-1.4\n${randomUUID()}`)
  return { name: 'roto.pdf', mimeType: 'application/pdf', buffer }
}

test('AC-210: dañado, con contraseña o recién borrado, lo dice y ofrece otra forma', async ({
  page,
  account,
  own,
}) => {
  const [first, second] = [aBook('uno.pdf', { pages: numbered(2) }), anUnreadablePdf()]
  const cases = [
    [locked(first), 'Este PDF tiene contraseña. Ábrelo en otra pestaña.'],
    [second, 'No se puede mostrar aquí. Prueba a abrirlo en otra pestaña o a descargarlo.'],
  ] as const
  await page.goto('/')
  await signIn(page, account)
  await expect(page.getByRole('searchbox')).toBeVisible()
  const isOffered = async () => {
    await expect(page.getByRole('link', { name: 'Abrir en otra pestaña' })).toBeVisible()
    await expect(page.getByRole('link', { name: 'Descargar' })).toBeVisible()
    await expect(loading(page)).toHaveCount(0)
  }
  for (const [file, text] of cases) {
    const { id } = await addDocument(own, { title: 'No se ve', file })
    await page.goto(`/documentos/${id}/ver`)
    await expect(page.getByRole('alert')).toContainText(text)
    await isOffered()
  }
  const id = await addHeavyBook(own)
  await page.goto(`/documentos/${id}/ver`)
  await expect(sheet(page, 1)).toContainText('Hoja 1, inventada')
  await succeed(own.patch(`/api/v1/documents/${id}`, { data: { is_trashed: true } }))
  await succeed(own.delete(`/api/v1/documents/${id}`))
  await goTo(page, 20)
  await expect(page.getByRole('alert')).toBeVisible()
  await isOffered()
})

test('AC-210: si no llega el propio visor, se recarga y se ve', async ({
  page,
  account,
  own,
  browserName,
}) => {
  test.skip(
    browserName === 'webkit',
    'Playwright no puede cortar ahí lo que pide el service worker',
  )
  const viewer = /\/assets\/pdf-[^/]+\.js$/
  await page.context().route(viewer, (request) => request.abort())
  await openViewer(page, account, await addBook(own, 'Manual', { pages: numbered(2) }))
  await expect(page.getByRole('alert')).toContainText('El visor no ha llegado a cargarse')
  await page.context().unroute(viewer)
  await button(page, 'Recargar la página').click()
  await expect(sheet(page, 1)).toContainText('Hoja 1, inventada')
})

test('AC-211: si se corta la conexión, se repite sin perder lo que ya se veía', async ({
  page,
  account,
  own,
}) => {
  await openViewer(page, account, await addHeavyBook(own))
  await expect(sheet(page, 1)).toContainText('Hoja 1, inventada')
  await expect(loading(page)).toHaveCount(0)
  await page.context().setOffline(true)
  await goTo(page, 20)
  await expect(page.getByRole('alert')).toContainText('No hay conexión con el servidor')
  await expectAccessible(page)
  await goTo(page, 1)
  await expect(sheet(page, 1)).toContainText('Hoja 1, inventada')
  await goTo(page, 20)
  await page.context().setOffline(false)
  await button(page, 'Volver a intentarlo').click()
  await expect(sheet(page, 20)).toContainText('Hoja 20, inventada')
  await expect(page.getByRole('alert')).toHaveCount(0)
})

test('AC-211: si termina la sesión, se vuelve a entrar y sigue por la misma página', async ({
  page,
  account,
  own,
}) => {
  await openViewer(page, account, await addHeavyBook(own))
  await expect(sheet(page, 1)).toContainText('Hoja 1, inventada')
  await page.waitForTimeout(1000) // si aún pide algo de la primera página, se adelantaría la ventana
  await page.context().clearCookies()
  await goTo(page, 20)
  const dialog = page.getByRole('dialog', { name: 'Tu sesión ha terminado' })
  await dialog.getByLabel('Contraseña', { exact: true }).fill(account.password)
  await dialog.getByRole('button', { name: 'Entrar' }).click()
  await expect(dialog).toHaveCount(0)
  await expect(sheet(page, 20)).toContainText('Hoja 20, inventada')
  await expect(pageNumber(page)).toHaveValue('20')
  await expect(page.getByRole('alert')).toHaveCount(0)
})

// Que no se pida nada a otro sitio lo comprueba cada prueba (AC-303).
test('AC-304 y AC-306: un PDF con malas intenciones no consigue nada', async ({
  page,
  account,
  own,
}) => {
  const surprises: string[] = []
  page.on('dialog', (dialog) => {
    surprises.push(dialog.message())
    void dialog.dismiss()
  })
  page.context().on('page', (opened) => surprises.push(opened.url()))
  page.on('download', (download) => surprises.push(download.url()))
  const { id } = await addDocument(own, { title: 'Malo', file: anEvilBook('malo.pdf') })
  await openViewer(page, account, id)
  await expect(sheet(page, 1)).toContainText('<img src=x onerror="window.hacked=1">')
  const things = sheet(page, 1).locator('.annotationLayer section')
  await expect(things).toHaveCount(9)
  for (const thing of await things.all()) {
    await thing.click()
    await page.keyboard.type('a')
  }
  await expect(page).toHaveURL(`/documentos/${id}/ver`)
  await expect(sheet(page, 1).getByRole('textbox')).toHaveCount(0)
  await goTo(page, 2)
  await sheet(page, 2).getByRole('link').click()
  await expect(pageNumber(page)).toHaveValue('1')
  expect(await page.evaluate(() => 'hacked' in window)).toBe(false)
  expect(surprises).toEqual([])
})

test('AC-307: al salir y volver atrás no se ve', async ({ page, account, own }) => {
  const id = await addBook(own, 'Manual', { pages: numbered(3) })
  await page.goto('/')
  await signIn(page, account)
  await expect(page.getByRole('searchbox')).toBeVisible()
  await page.goto(`/documentos/${id}/ver`)
  await expect(sheet(page, 1)).toContainText('Hoja 1, inventada')
  await page.goto('/')
  await button(page, 'Menú').click()
  await button(page, 'Salir').click()
  await expect(page.getByLabel('Usuario')).toBeVisible()
  await page.goBack()
  await expect(page.getByLabel('Usuario')).toBeVisible()
  await expect(page.getByText(/Hoja 1|Manual/)).toHaveCount(0)
})
