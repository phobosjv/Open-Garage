/** Con las capturas ya hechas, numera el índice de cada manual y guarda su PDF. */

import { readdir, writeFile } from 'node:fs/promises'
import { basename } from 'node:path'

import { expect, test, type Page } from '@playwright/test'
import { getDocument } from 'pdfjs-dist/legacy/build/pdf.mjs'

const FOLDER = new URL('../../docs/manual/', import.meta.url)
/** De ahí los sirve la web. */
const PUBLIC = new URL('../public/', import.meta.url)
const MANUALS = [
  { source: 'manual.html', captures: 'capturas', finished: 'manual-de-uso.pdf' },
  {
    source: 'administracion.html',
    captures: 'administracion',
    finished: 'manual-de-administracion.pdf',
  },
]

for (const { source, captures, finished } of MANUALS) {
  test(finished, async ({ page }) => {
    await page.goto(new URL(source, FOLDER).href)
    await expectEveryCapture(page, captures)
    const pdf = await numberAndPrint(page)
    expect(await emptySheets(pdf), 'hojas casi vacías').toEqual([])
    expect(await brokenOrders(pdf, page), 'órdenes que no se copian enteras').toEqual([])
    await writeFile(new URL(finished, PUBLIC), pdf)
  })
}

async function numberAndPrint(page: Page): Promise<Buffer> {
  await page.evaluate(writeEdition, dateOf(new Date()))
  await page.evaluate(writeIndex, [])

  // La primera vuelta dice en qué página cae cada capítulo; la segunda ya lo lleva escrito.
  const chapters = await page.locator('.capitulo h1').allTextContents()
  const pages = await chapterPages(await print(page), chapters)
  await page.evaluate(writeIndex, pages)
  const finished = await print(page)
  expect(await chapterPages(finished, chapters), 'el índice ha movido las páginas').toEqual(pages)
  return finished
}

const dateOf = (day: Date) => new Intl.DateTimeFormat('es-ES', { dateStyle: 'long' }).format(day)

/** Se ven todas las que usa el manual, y no sobra ninguna. */
async function expectEveryCapture(page: Page, captures: string) {
  const shown = await page.evaluate(async () => {
    await document.fonts.ready
    const images = [...document.images]
    await Promise.all(images.map((image) => image.decode()))
    return images.map(({ src }) => src)
  })
  const taken = await readdir(new URL(`generado/${captures}/`, FOLDER))
  expect(taken.sort()).toEqual(shown.map((src) => basename(src)).sort())
}

function print(page: Page): Promise<Buffer> {
  return page.pdf({ preferCSSPageSize: true, printBackground: true, tagged: true, outline: true })
}

/** Se miran en el índice que Chromium mete en el PDF. */
async function chapterPages(pdf: Buffer, chapters: readonly string[]): Promise<number[]> {
  const file = await getDocument({ data: new Uint8Array(pdf) }).promise
  const marks = await file.getOutline()
  const pages = chapters.map(async (name) => {
    const dest = marks.find(({ title }) => title === name)?.dest
    if (!dest) throw new Error(`«${name}» no sale en el índice del PDF`)
    const target = typeof dest === 'string' ? await file.getDestination(dest) : dest
    return 1 + (await file.getPageIndex(target![0]))
  })
  return Promise.all(pages)
}

/** Una frase suelta que ha pasado a otra hoja. Se arregla en el manual, repartiendo mejor el texto. */
async function emptySheets(pdf: Buffer): Promise<number[]> {
  const file = await getDocument({ data: new Uint8Array(pdf) }).promise
  const empty: number[] = []
  for (let number = 2; number <= file.numPages; number += 1) {
    const { items } = await (await file.getPage(number)).getTextContent()
    const written = items.reduce((sum, item) => sum + ('str' in item ? item.str.length : 0), 0)
    if (written < 300) empty.push(number)
  }
  return empty
}

/** Una orden partida en dos líneas, al copiarla del PDF, serían dos órdenes. */
async function brokenOrders(pdf: Buffer, page: Page): Promise<string[]> {
  const blocks = await page.locator('pre').allTextContents()
  const orders = blocks.flatMap((block) => block.trim().split('\n'))
  const file = await getDocument({ data: new Uint8Array(pdf) }).promise
  let written = ''
  for (let number = 1; number <= file.numPages; number += 1) {
    const { items } = await (await file.getPage(number)).getTextContent()
    for (const item of items) if ('str' in item) written += item.str + (item.hasEOL ? '\n' : '')
    written += '\n'
  }
  const lines = new Set(written.split('\n').map((line) => line.trim()))
  return orders.filter((order) => !lines.has(order.trim()))
}

function writeEdition(date: string) {
  document.querySelector('#edicion')!.textContent = `Edición del ${date}`
}

function writeIndex(pages: readonly number[]) {
  const lines = [...document.querySelectorAll('.capitulo')].map((chapter, index) => {
    const line = document.createElement('li')
    const name = document.createElement('a')
    name.href = `#${chapter.id}`
    name.textContent = chapter.querySelector('h1')!.textContent
    const [page, number] = [document.createElement('span'), document.createElement('span')]
    page.className = 'pagina'
    page.textContent = String(pages[index] ?? '')
    number.className = 'numero'
    number.textContent = String(index + 1)
    line.append(name, page, number)
    return line
  })
  document.querySelector('#indice')!.replaceChildren(...lines)
}
