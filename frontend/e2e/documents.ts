import { randomUUID } from 'node:crypto'

import type { APIRequestContext } from '@playwright/test'

import { expect, succeed } from './support'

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

function joinObjects(objects: readonly string[]): Buffer {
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

interface NewDocument {
  title: string
  kind?: string
  /** El nombre de una categoría de las que hay siempre. */
  category?: string
  vehicles?: readonly string[]
  models?: readonly string[]
  /** Lo que pone en cada página. */
  pages?: readonly string[]
}

export async function addDocument(own: APIRequestContext, wanted: NewDocument) {
  const { title, kind = 'manual', category = 'Motor', vehicles = [], models = [] } = wanted
  // El servidor no admite dos veces el mismo fichero: cada uno lleva algo distinto.
  const pages = wanted.pages ?? [`Hoja ${randomUUID()}`]
  const form = new FormData()
  form.append('title', title)
  form.append('kind', kind)
  form.append('category_id', await findCategory(own, category))
  for (const id of vehicles) form.append('vehicle_ids', id)
  for (const id of models) form.append('model_ids', id)
  const file = new Uint8Array(makePdf(pages))
  form.append('file', new Blob([file], { type: 'application/pdf' }), 'documento.pdf')
  const created = await succeed(own.post('/api/v1/documents', { multipart: form }))
  return (await created.json()) as { id: string }
}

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
