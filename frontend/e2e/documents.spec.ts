import { randomUUID } from 'node:crypto'
import { rm } from 'node:fs/promises'

import type { Page } from '@playwright/test'

import {
  addDocument,
  aLargePdf,
  aNewPdf,
  aWord,
  countNamed,
  recordProgress,
  slowNetwork,
  waitUntilRead,
  whatIsDownloaded,
  whatOpens,
} from './documents'
import { makePhoto, type PickedFile } from './photos'
import {
  addVehicle,
  expect,
  expectAccessible,
  expectNoSideScroll,
  findModel,
  signIn,
  succeed,
  test,
  type Account,
} from './support'

const UPLOAD = '/documentos/subir'
const heading = (page: Page, name: string) => page.getByRole('heading', { name, exact: true })
const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true })
const notice = (page: Page) => page.getByRole('main').getByRole('status').last()

async function open(page: Page, account: Account, path: string) {
  await page.goto(path)
  await signIn(page, account)
}

async function fillIn(page: Page, file: PickedFile | string) {
  await page.getByLabel('Elegir un fichero').setInputFiles(file)
  await page.getByLabel('Qué es').selectOption('Manual')
  await page.getByLabel('De qué trata').selectOption('Frenos')
}

/** «Abrir» lleva al visor, y desde él se abre en otra pestaña. */
async function openFromViewer(page: Page, id: string) {
  await page.getByRole('link', { name: 'Abrir' }).click()
  await expect(page).toHaveURL(`/documentos/${id}/ver`)
  await button(page, 'Más opciones').click()
  return whatOpens(page, 'Abrir en otra pestaña')
}

test('AC-015: se sube desde la ficha de un coche, y se ve sola cuando está lista', async ({
  page,
  account,
  own,
}) => {
  const { id } = await addVehicle(own, 'Ibiza rojo')
  await open(page, account, `/coches/${id}`)
  await page.getByRole('link', { name: 'Subir documento' }).click()
  await expect(page).toHaveURL(UPLOAD)
  // Al recargar, el coche sigue elegido.
  await page.reload()
  await fillIn(page, aNewPdf('frenos_ibiza_v2.pdf'))
  await expect(page.getByLabel('Título')).toHaveValue('Frenos ibiza v2')
  await expect(button(page, 'Quitar Ibiza rojo')).toBeVisible()
  const progress = await recordProgress(page)
  await button(page, 'Subir documento').click()

  await expect(heading(page, 'Frenos ibiza v2')).toBeVisible()
  await expect(page).toHaveURL(/\/documentos\/[0-9a-f-]{36}$/)
  await expect(page.getByText('Manual, en Frenos')).toBeVisible()
  await expect(page.getByRole('link', { name: /^Ibiza rojo/ })).toBeVisible()
  await expect(page.getByText('Solo tu taller')).toBeVisible()
  expect((await progress())[0]).toMatch(/^Subiendo: \d+ %, /)
  // Sin recargar la página.
  await expect(notice(page)).toBeEmpty({ timeout: 30_000 })
  await page.goBack()
  await expect(heading(page, 'De este coche')).toBeVisible()
  await expect(page.getByRole('link', { name: /^Frenos ibiza v2/ })).toBeVisible()
})

test('AC-016: se abre el documento, no la web, y se descarga el original', async ({
  page,
  account,
  own,
}) => {
  await open(page, account, '/')
  await expect(page.getByRole('searchbox')).toBeVisible()
  // Con la copia de la aplicación ya en marcha.
  await page.evaluate(async () => {
    await navigator.serviceWorker.ready
  })
  await page.reload()
  const text = {
    name: 'notas.txt',
    mimeType: 'text/plain',
    buffer: Buffer.from(`Apriete ñ ${randomUUID()}`),
  }
  const photo = await makePhoto(page, { width: 40 + Math.floor(Math.random() * 900), height: 30 })
  const files: [PickedFile, RegExp][] = [
    [aNewPdf('manual.pdf'), /^application\/pdf/],
    [photo, /^image\/jpeg/],
    [text, /^text\/plain/],
  ]
  for (const [file, type] of files) {
    const { id } = await addDocument(own, { title: file.name, file })
    await page.goto(`/documentos/${id}`)
    await expect(heading(page, file.name)).toBeVisible()
    const opened = file === text ? await whatOpens(page) : await openFromViewer(page, id)
    expect(opened.status).toBeLessThan(400)
    expect(opened.type).toMatch(type)
    expect((await whatIsDownloaded(page)).equals(file.buffer)).toBe(true)
  }
})

test('AC-016: un Word se descarga siempre, y se abre cuando está su versión en PDF', async ({
  page,
  account,
  own,
}) => {
  test.slow()
  const file = aWord('notas.docx', `Apriete de la culata ${randomUUID()}`)
  const { id } = await addDocument(own, { title: 'Notas', file })
  await open(page, account, `/documentos/${id}`)
  await expect(page.getByRole('link', { name: 'Descargar' })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Abrir' })).toBeVisible({ timeout: 60_000 })
  await expect(notice(page)).toBeEmpty()
  expect((await openFromViewer(page, id)).type).toMatch(/^application\/pdf/)
  expect((await whatIsDownloaded(page)).equals(file.buffer)).toBe(true)
})

test('AC-017: se corrigen los datos, los coches y los modelos', async ({ page, account, own }) => {
  const [ibiza] = await Promise.all([addVehicle(own, 'Ibiza rojo'), addVehicle(own, 'La Vespa')])
  const { id } = await addDocument(own, {
    title: 'Frenos',
    vehicles: [ibiza.id],
    models: [ibiza.model.id],
  })
  await open(page, account, `/documentos/${id}`)
  await page.getByRole('link', { name: 'Corregir datos' }).click()
  await page.getByLabel('Título').fill('Frenos traseros')
  await page.getByLabel('De qué trata').selectOption('Frenos')
  await page.getByLabel('Descripción').fill('Página 12\n<b>con ojo</b>')
  await button(page, 'Quitar Ibiza rojo').click()
  await page.getByRole('button', { name: /^Quitar SEAT/ }).click()
  await button(page, 'Añadir coche').click()
  await page.getByRole('dialog').getByRole('button', { name: 'La Vespa' }).click()
  await button(page, 'Añadir modelo').click()
  await page.getByLabel('Marca, modelo o motor').fill('vespa')
  await page.getByRole('dialog').getByRole('listitem').first().click()
  await button(page, 'Guardar').click()

  await expect(heading(page, 'Frenos traseros')).toBeVisible()
  await expect(page.getByText('Manual, en Frenos')).toBeVisible()
  // AC-304: lo escrito se lee tal cual.
  await expect(page.getByText('<b>con ojo</b>')).toBeVisible()
  await expect(page.getByRole('link', { name: /^La Vespa/ })).toBeVisible()
  await expect(page.getByText(/^Vespa .*, /)).toBeVisible()
  await expect(page.getByRole('link', { name: /^Ibiza rojo/ })).toHaveCount(0)
})

test('AC-106: el repetido se vincula al coche elegido, y se saca de la papelera', async ({
  page,
  account,
  own,
}) => {
  const { id: vehicle } = await addVehicle(own, 'Ibiza rojo')
  const file = aNewPdf('frenos.pdf')
  const { id } = await addDocument(own, { title: 'El que ya estaba', file })
  await succeed(own.patch(`/api/v1/documents/${id}`, { data: { is_trashed: true } }))
  await open(page, account, `/coches/${vehicle}`)
  await page.getByRole('link', { name: 'Subir documento' }).click()
  await fillIn(page, file)
  await button(page, 'Subir documento').click()
  await expect(page.getByText('Ya tienes ese documento, pero está en la papelera')).toBeVisible()
  await expect(page.getByText('El que ya estaba')).toBeVisible()
  await expectAccessible(page)
  await button(page, 'Recuperarlo y vincularlo a Ibiza rojo').click()
  await expect(page).toHaveURL(`/documentos/${id}`)
  await expect(page.getByRole('link', { name: /^Ibiza rojo/ })).toBeVisible()
  await expect(page.getByText(/papelera/)).toHaveCount(0)
})

test('AC-107: el que comparte otro taller se abre y se vincula, y no se corrige', async ({
  page,
  account,
  own,
  neighbour,
}) => {
  await addVehicle(own, 'Ibiza rojo')
  // Lo ven todos los talleres, también los de las demás pruebas: es de un modelo que ninguna usa.
  const { id: model } = await findModel(own, 'renault 5')
  const data = { title: 'De otro taller', kind: 'other', models: [model] }
  const { id } = await addDocument(neighbour, data)
  await succeed(neighbour.put(`/api/v1/documents/${id}/sharing`))
  await open(page, account, `/documentos/${id}`)
  await expect(page.getByText('Todos los talleres. Lo comparte otro')).toBeVisible()
  await expect(page.getByRole('link', { name: 'Abrir' })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Corregir datos' })).toHaveCount(0)
  await page.getByRole('link', { name: 'Elegir mis coches' }).click()
  await expect(page.getByLabel('Título')).toHaveCount(0)
  await button(page, 'Añadir coche').click()
  await page.getByRole('dialog').getByRole('button', { name: 'Ibiza rojo' }).click()
  await expectAccessible(page)
  await button(page, 'Guardar').click()
  await expect(page.getByRole('link', { name: /^Ibiza rojo/ })).toBeVisible()
  await succeed(neighbour.delete(`/api/v1/documents/${id}/sharing`))
})

test('AC-109 y AC-110: se cancela un envío, y salir a medias pregunta antes', async ({
  page,
  account,
  own,
}, testInfo) => {
  await open(page, account, UPLOAD)
  await fillIn(page, await aLargePdf(testInfo.outputPath('grande.pdf'), 150))
  await slowNetwork(page, 20_000_000)
  await button(page, 'Subir documento').click()
  await expect(page.getByText(/^Subiendo: [1-9]\d* %/)).toBeVisible()
  await expectAccessible(page)
  await button(page, 'Cancelar').click()
  await expect(button(page, 'Subir documento')).toBeFocused()
  await expect(page.getByLabel('Título')).toHaveValue('Grande')
  await expect(page.getByRole('alert')).toHaveCount(0)

  await button(page, 'Subir documento').click()
  await expect(page.getByText(/^Subiendo: [1-9]\d* %/)).toBeVisible()
  await button(page, 'Volver').click()
  await page
    .getByRole('dialog')
    .getByRole('button', { name: /^Salir/ })
    .click()
  await expect(page.getByRole('searchbox')).toBeVisible()
  expect(await countNamed(own, 'grande')).toBe(0)
})

test('AC-205: si la sesión termina, se vuelve a entrar y se sube sin perder nada', async ({
  page,
  account,
}, testInfo) => {
  test.slow()
  await open(page, account, UPLOAD)
  await fillIn(page, await aLargePdf(testInfo.outputPath('grande.pdf'), 12))
  await page.context().clearCookies()
  await button(page, 'Subir documento').click()
  const dialog = page.getByRole('dialog', { name: 'Tu sesión ha terminado' })
  await expect(dialog).toBeVisible()
  await dialog.getByLabel('Contraseña', { exact: true }).fill(account.password)
  await dialog.getByRole('button', { name: 'Entrar' }).click()
  await expect(dialog).toHaveCount(0)
  await expect(page.getByLabel('Título')).toHaveValue('Grande')
  await button(page, 'Subir documento').click()
  await expect(heading(page, 'Grande')).toBeVisible({ timeout: 60_000 })
})

test('AC-206: lo que no se admite se dice junto al fichero', async ({ page, account }) => {
  await open(page, account, UPLOAD)
  const sent: string[] = []
  page.on('request', (request) => sent.push(`${request.method()} ${request.url()}`))
  const video = { name: 'video.mp4', mimeType: 'video/mp4', buffer: Buffer.from('x') }
  await page.getByLabel('Elegir un fichero').setInputFiles(video)
  await expect(page.getByRole('alert')).toContainText('Solo se admiten PDF, fotos')
  expect(sent.filter((one) => one.startsWith('POST'))).toEqual([])

  await fillIn(page, aWord('macros.docx', 'x', { macros: true }))
  await button(page, 'Subir documento').click()
  const file = page.getByRole('group', { name: 'macros.docx' })
  await expect(file).toContainText('No se admiten documentos con macros')
  await expect(file).toBeFocused()
  await expectAccessible(page)
})

test('AC-209: un fichero que cambia o se borra después de elegirlo se pide otra vez', async ({
  page,
  account,
}, testInfo) => {
  const path = await aLargePdf(testInfo.outputPath('grande.pdf'), 1)
  await open(page, account, UPLOAD)
  await fillIn(page, path)
  const changes = [() => aLargePdf(path, 2), () => rm(path)]
  for (const change of changes) {
    await change()
    await button(page, 'Subir documento').click()
    await expect(page.getByText('Ese fichero ha cambiado o ya no está')).toBeVisible()
    await page.getByLabel('Elegir otro').setInputFiles(await aLargePdf(path, 3))
    await expect(page.getByText('Ese fichero ha cambiado')).toHaveCount(0)
  }
  await button(page, 'Subir documento').click()
  await expect(heading(page, 'Grande')).toBeVisible()
})

test('AC-208: uno inventado y uno de otro taller se ven igual', async ({
  page,
  account,
  neighbour,
}) => {
  const { id } = await addDocument(neighbour, { title: 'Privado de otro' })
  await open(page, account, '/')
  await expect(page.getByRole('searchbox')).toBeVisible()
  for (const strange of [id, randomUUID(), '..%2Faccounts']) {
    for (const path of [`/documentos/${strange}`, `/documentos/${strange}/editar`]) {
      await page.goto(path)
      await expect(page.getByRole('alert')).toContainText('No se encontró')
      await expect(page.getByRole('link', { name: 'Ir al inicio' })).toBeVisible()
      await expect(page.getByText('Privado de otro')).toHaveCount(0)
    }
  }
})

test('AC-014: al volver de un documento, los resultados siguen ahí', async ({
  page,
  account,
  own,
}) => {
  const pages = [
    'Hoja inventada, sin nada más que decir',
    'El par de apriete de la culata, en frío',
  ]
  const { id } = await addDocument(own, { title: 'Manual de taller', pages })
  await waitUntilRead(own, id)
  await open(page, account, '/')
  await page.getByRole('searchbox').fill('culata')
  await page.getByRole('searchbox').press('Enter')
  await page.getByRole('button', { name: /^Ver el documento/ }).click()
  // Lo encontrado se abre por su página.
  const found = page.getByRole('link', { name: /pág\./ })
  await expect(found).toHaveAttribute('href', `/documentos/${id}/ver`)
  await page.getByRole('link', { name: /^Manual de taller/ }).click()
  await expect(page.getByRole('link', { name: 'Descargar' })).toBeVisible()
  await page.goBack()
  await expect(page.getByRole('searchbox')).toHaveValue('culata')
  await expect(found).toBeVisible()
})

test('AC-402: subir y corregir solo con el teclado', async ({ page, account, own }) => {
  await addVehicle(own, 'Ibiza rojo')
  await open(page, account, UPLOAD)
  const choosing = page.waitForEvent('filechooser')
  await page.getByLabel('Elegir un fichero').focus()
  await page.keyboard.press('Enter')
  await (await choosing).setFiles(aNewPdf('frenos.pdf'))
  await expect(page.getByRole('region', { name: 'Datos del documento' })).toBeFocused()
  await page.getByLabel('Qué es').selectOption('Manual')
  await page.getByLabel('De qué trata').selectOption('Frenos')
  await button(page, 'Añadir coche').focus()
  await page.keyboard.press('Enter')
  await page.getByRole('dialog').getByRole('button', { name: 'Ibiza rojo' }).focus()
  await page.keyboard.press('Enter')
  await expect(button(page, 'Añadir coche')).toBeFocused()
  await button(page, 'Quitar Ibiza rojo').focus()
  await page.keyboard.press('Enter')
  await expect(button(page, 'Añadir coche')).toBeFocused()
  await page.getByLabel('Título').focus()
  await page.keyboard.press('Enter')
  await expect(heading(page, 'Frenos')).toBeVisible()
  await expect(heading(page, 'Frenos')).toBeFocused()
})

test('AC-104, AC-401 y AC-403: textos largos, móvil pequeño y letra al doble', async ({
  page,
  account,
  own,
}) => {
  test.slow()
  const long = 'W'.repeat(60)
  const { id: vehicle, model } = await addVehicle(own, long)
  const { id } = await addDocument(own, {
    title: 'M'.repeat(150),
    description: `${'W'.repeat(200)}\nOtra línea`,
    vehicles: [vehicle],
    models: [model.id],
  })
  const check = async () => {
    await expectAccessible(page)
    for (const size of ['200%', '100%']) {
      await page.evaluate((value) => (document.documentElement.style.fontSize = value), size)
      await expectNoSideScroll(page)
    }
  }
  await page.setViewportSize({ width: 320, height: 640 })
  await open(page, account, `/documentos/${id}`)
  await expect(page.getByText('Otra línea')).toBeVisible()
  await expect(page.getByRole('link', { name: new RegExp(long) })).toBeVisible()
  await check()
  await page.goto(`/documentos/${id}/editar`)
  await expect(button(page, 'Guardar')).toBeVisible()
  await check()
  await page.goto(UPLOAD)
  await expect(page.getByText('Elegir un fichero')).toBeVisible()
  await check()
  await page.getByLabel('Elegir un fichero').setInputFiles(aNewPdf(`${long}${long}.pdf`))
  await expect(button(page, 'Subir documento')).toBeVisible()
  await check()
  await page.goto(`/coches/${vehicle}`)
  await expect(page.getByRole('link', { name: 'Subir documento' })).toBeVisible()
  await check()
})
