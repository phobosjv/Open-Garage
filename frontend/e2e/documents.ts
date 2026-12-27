import { randomUUID } from 'node:crypto'
import { readFile, writeFile } from 'node:fs/promises'
import { connect, createServer, type AddressInfo, type Socket } from 'node:net'
import { crc32 } from 'node:zlib'

import type { APIRequestContext, Page } from '@playwright/test'

import type { PickedFile } from './photos'
import { expect, succeed, test } from './support'

/** Para elegirlo en la web. */
export function aPdf(name: string, pages: readonly string[]): PickedFile {
  return { name, mimeType: 'application/pdf', buffer: makePdf(pages) }
}

/** Un PDF inventado, con el texto de cada página. Lo bastante sencillo para escribirlo a mano. */
export function makePdf(pages: readonly string[]): Buffer {
  const pageAt = (index: number) => 4 + index * 2
  const kids = pages.map((_, index) => `${pageAt(index)} 0 R`).join(' ')
  const objects = [
    '<< /Type /Catalog /Pages 2 0 R >>',
    `<< /Type /Pages /Count ${pages.length} /Kids [${kids}] >>`,
    '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>',
    ...pages.flatMap((text, index) => {
      const content = drawText(text)
      return [
        '<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] ' +
          `/Resources << /Font << /F1 3 0 R >> >> /Contents ${pageAt(index) + 1} 0 R >>`,
        `<< /Length ${content.length} >>\nstream\n${content}\nendstream`,
      ]
    }),
  ]
  return joinObjects(objects)
}

function drawText(text: string): string {
  const lines = text.match(/.{1,70}(?:\s|$)/g) ?? []
  const shown = lines.map((line) => `(${line.trim().replace(/[()\\]/g, '\\$&')}) Tj T*`)
  return `BT /F1 12 Tf 60 780 Td 16 TL ${shown.join(' ')} ET`
}

export function joinObjects(objects: readonly string[]): Buffer {
  let body = '%PDF-1.4\n'
  const offsets = objects.map((object, index) => {
    const offset = body.length
    body += `${index + 1} 0 obj\n${object}\nendobj\n`
    return offset
  })
  const rows = offsets.map((offset) => `${String(offset).padStart(10, '0')} 00000 n \n`).join('')
  const size = objects.length + 1
  const table = `xref\n0 ${size}\n0000000000 65535 f \n${rows}`
  const end = `trailer\n<< /Size ${size} /Root 1 0 R >>\nstartxref\n${body.length}\n%%EOF\n`
  // Cada letra es un byte: por eso las posiciones se cuentan en letras.
  return Buffer.from(body + table + end, 'latin1')
}

const OFFICE = 'http://schemas.openxmlformats.org'
const WORD_TYPE = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'

/** Un Word inventado con una sola frase. Con macros, por dentro dice que las lleva. */
export function aWord(name: string, text: string, { macros = false } = {}): PickedFile {
  const xml = '<?xml version="1.0" encoding="UTF-8"?>'
  const main = `<w:document xmlns:w="${OFFICE}/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>`
  const link = `Type="${OFFICE}/officeDocument/2006/relationships/officeDocument"`
  const buffer = zip({
    '[Content_Types].xml':
      `${xml}<Types xmlns="${OFFICE}/package/2006/content-types">` +
      '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>' +
      `<Override PartName="/word/document.xml" ContentType="${WORD_TYPE}.main+xml"/></Types>`,
    '_rels/.rels':
      `${xml}<Relationships xmlns="${OFFICE}/package/2006/relationships">` +
      `<Relationship Id="r1" ${link} Target="word/document.xml"/></Relationships>`,
    'word/document.xml': `${xml}${main}${text}</w:t></w:r></w:p></w:body></w:document>`,
    ...(macros ? { 'word/vbaProject.bin': 'x' } : {}),
  })
  return { name, mimeType: WORD_TYPE, buffer }
}

/** Un ZIP sin comprimir. */
function zip(files: Readonly<Record<string, string>>): Buffer {
  const bodies: Buffer[] = []
  const index: Buffer[] = []
  let offset = 0
  for (const [path, text] of Object.entries(files)) {
    const [name, content] = [Buffer.from(path), Buffer.from(text)]
    const about = Buffer.alloc(26)
    about.writeUInt16LE(20, 0)
    about.writeUInt32LE(crc32(content), 10)
    about.writeUInt32LE(content.length, 14)
    about.writeUInt32LE(content.length, 18)
    about.writeUInt16LE(name.length, 22)
    const place = Buffer.alloc(14)
    place.writeUInt32LE(offset, 10)
    const body = Buffer.concat([Buffer.from('PK\x03\x04'), about, name, content])
    index.push(Buffer.concat([Buffer.from('PK\x01\x02\x14\x00'), about, place, name]))
    bodies.push(body)
    offset += body.length
  }
  const end = Buffer.alloc(18)
  end.writeUInt16LE(index.length, 4)
  end.writeUInt16LE(index.length, 6)
  end.writeUInt32LE(Buffer.concat(index).length, 8)
  end.writeUInt32LE(offset, 12)
  return Buffer.concat([...bodies, ...index, Buffer.from('PK\x05\x06'), end])
}

interface NewDocument {
  title: string
  kind?: string
  /** El nombre de una categoría de las que hay siempre. */
  category?: string
  /** Si no se dice y no lleva marcas, modelos ni coches, es general (DOC-R002). */
  isGeneral?: boolean
  /** Como salen en la lista de marcas. */
  brands?: readonly string[]
  vehicles?: readonly string[]
  models?: readonly string[]
  description?: string
  /** Si no se dice, un PDF con estas páginas. */
  file?: PickedFile
  /** Lo que pone en cada página. */
  pages?: readonly string[]
}

export async function addDocument(own: APIRequestContext, wanted: NewDocument) {
  const { title, kind = 'manual', category = 'Motor' } = wanted
  // El servidor no admite dos veces el mismo fichero: cada uno lleva algo distinto.
  const { file = aPdf('documento.pdf', wanted.pages ?? [`Hoja ${randomUUID()}`]) } = wanted
  const form = new FormData()
  form.append('title', title)
  form.append('kind', kind)
  form.append('category_id', await findCategory(own, category))
  addCars(form, wanted)
  if (wanted.description) form.append('description', wanted.description)
  const content = new Blob([new Uint8Array(file.buffer)], { type: file.mimeType })
  form.append('file', content, file.name)
  const created = await succeed(own.post('/api/v1/documents', { multipart: form }))
  return (await created.json()) as { id: string }
}

/** Para qué coches sirve. Si no se dice nada, es general (DOC-R002). */
function addCars(
  form: FormData,
  { isGeneral, brands = [], vehicles = [], models = [] }: NewDocument,
) {
  form.append(
    'is_general',
    String(isGeneral ?? brands.length + vehicles.length + models.length === 0),
  )
  for (const name of brands) form.append('brands', name)
  for (const id of vehicles) form.append('vehicle_ids', id)
  for (const id of models) form.append('model_ids', id)
}

/** Los datos obligatorios de una subida desde la web. */
export async function fillIn(page: Page, file: PickedFile | string, forEveryCar = false) {
  await page.getByLabel('Elegir un fichero').setInputFiles(file)
  await page.getByLabel('Qué es').selectOption('Manual')
  await page.getByLabel('De qué trata').selectOption('Frenos')
  // Sin un coche ya elegido, hay que decir para qué coches sirve (DOC-R002).
  if (forEveryCar) await everything(page).check()
}

export const everything = (page: Page) => page.getByRole('checkbox', { name: 'Todos los coches' })

async function findCategory(own: APIRequestContext, name: string): Promise<string> {
  const all = await succeed(own.get('/api/v1/categories', { params: { limit: 100 } }))
  const { items } = (await all.json()) as { items: { id: string; name: string }[] }
  return items.find((one) => one.name === name)!.id
}

/** Espera a que el worker haya leído su texto. */
export async function waitUntilRead(own: APIRequestContext, id: string) {
  const read = async () => {
    const document = await (await succeed(own.get(`/api/v1/documents/${id}`))).json()
    return document.preparation.state as string
  }
  await expect.poll(read, { timeout: 30_000 }).toBe('ready')
}

/** Un PDF que nadie más tiene. */
export const aNewPdf = (name: string) =>
  aPdf(name, [`Hoja inventada ${randomUUID()}, sin nada más`])

/** Cuántos documentos del taller se llaman así, para el servidor. */
export async function countNamed(own: APIRequestContext, text: string): Promise<number> {
  const found = await succeed(own.post('/api/v1/document-searches', { data: { text } }))
  return ((await found.json()) as { total: number }).total
}

/** Lo que va diciendo la página mientras se envía. Va demasiado rápido para mirarlo desde fuera. */
export async function recordProgress(page: Page): Promise<() => Promise<string[]>> {
  await page.evaluate(() => {
    const seen: string[] = []
    Object.assign(window, { seen })
    new MutationObserver(() => {
      const shown = document.querySelector('progress')?.previousElementSibling?.textContent
      if (shown && seen.at(-1) !== shown) seen.push(shown)
    }).observe(document.body, { subtree: true, childList: true, characterData: true })
  })
  return () => page.evaluate(() => (window as unknown as { seen: string[] }).seen)
}

/** Lo que llega al pulsar ese enlace, mirado desde fuera de la página: puede acabar en otro programa. */
export async function whatOpens(page: Page, name = 'Abrir') {
  const opened = page
    .context()
    .waitForEvent('response', (response) => /\/(file|pdf)(\?|$)/.test(response.url()))
  await page.getByRole('link', { name, exact: true }).click()
  const response = await opened
  return { status: response.status(), type: response.headers()['content-type'] }
}

export async function whatIsDownloaded(page: Page) {
  const downloading = page.waitForEvent('download', {
    // Un navegador sin ventana también descarga el PDF que se acaba de abrir en otra pestaña.
    predicate: (download) => download.url().includes('download=true'),
  })
  await page.getByRole('link', { name: 'Descargar' }).click()
  return readFile(await (await downloading).path())
}

/** Tan grande que da tiempo a hacer algo mientras se envía. */
export async function aLargePdf(path: string, megabytes: number): Promise<string> {
  const { buffer } = aNewPdf('grande.pdf')
  await writeFile(path, Buffer.concat([buffer, Buffer.alloc(megabytes * 1024 * 1024, '\n')]))
  return path
}

interface SlowProxy {
  /** Dónde está la web, pasando por aquí. */
  url: string
  close: () => Promise<void>
}

/**
 * Un paso entre el navegador y la web que frena lo que se envía, para que dé tiempo a hacer algo
 * mientras se sube un fichero. Solo Chromium deja frenar la red por sí mismo, y en el del iPhone
 * interceptar la petición le quita los avisos de cuánto lleva enviado.
 */
async function slowProxy(target: string, bytesPerSecond: number): Promise<SlowProxy> {
  const { hostname, port, protocol } = new URL(target)
  const targetPort = Number(port || (protocol === 'https:' ? 443 : 80))
  const sockets = new Set<Socket>()
  const server = createServer((client) => {
    const upstream = connect(targetPort, hostname)
    for (const socket of [client, upstream]) {
      sockets.add(socket)
      socket.on('close', () => sockets.delete(socket))
    }
    client.on('data', (chunk: Buffer) => {
      upstream.write(chunk)
      client.pause()
      setTimeout(() => client.resume(), (1000 * chunk.length) / bytesPerSecond)
    })
    upstream.pipe(client)
    client.on('end', () => upstream.end())
    client.on('error', () => upstream.destroy())
    upstream.on('error', () => client.destroy())
  })
  await new Promise<void>((resolve) => server.listen(0, '127.0.0.1', resolve))
  const url = new URL(target)
  url.hostname = '127.0.0.1'
  url.port = String((server.address() as AddressInfo).port)
  const close = () => {
    for (const socket of sockets) socket.destroy()
    return new Promise<void>((resolve) => server.close(() => resolve()))
  }
  return { url: url.origin, close }
}

/** Una prueba con lo que se envía frenado: da tiempo a cancelar antes de que llegue entero. */
export const slow = test.extend({
  baseURL: async ({ baseURL }, use) => {
    const proxy = await slowProxy(baseURL!, 5_000_000)
    await use(proxy.url)
    await proxy.close()
  },
})
