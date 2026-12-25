import { act, fireEvent, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, expect, test, vi } from 'vitest'

import type { DocumentResponse } from '../../lib/api-types'
import {
  aCategory,
  aDocument,
  aFound,
  aPage,
  aPreparation,
  aServedFile,
  aSession,
  CATEGORIES,
  failure,
  fakeApi,
  ok,
  unreachable,
} from '../../test/fake-api'
import { renderApp } from '../../test/render-app'
import type { Chapter, Pdf, PdfOptions } from './pdf'

/** pdf.js necesita un navegador de verdad: cómo dibuja se comprueba con Playwright. */
const openPdf = vi.hoisted(() => vi.fn<(options: PdfOptions) => Promise<Pdf>>())
vi.mock('./pdf', () => ({ openPdf }))

const PAGE = '/documentos/documento-1/ver'
const GET = 'GET /documents/documento-1'
const FILE = `${GET}/file`
const BASE = { 'GET /sessions/current': ok(aSession()), [CATEGORIES]: aPage([aCategory()]) }
const SEARCH = 'POST /document-searches?limit=20&offset=0'

function aPdf(pages: number, chapters: Chapter[] = []) {
  return {
    pages,
    chapters: () => Promise.resolve(chapters),
    goTo: vi.fn((page: number) => page <= pages),
    goToChapter: vi.fn(),
    zoomBy: vi.fn(),
    toggleZoom: vi.fn(),
    fit: vi.fn(),
  }
}

/** Con qué se ha abierto el PDF la última vez. */
const opened = () => openPdf.mock.lastCall![0]

/** Abre el visor de un documento así. `pdf` es lo que se encuentra pdf.js. */
function openViewer(pdf = aPdf(60), changes: Partial<DocumentResponse> = {}, more = {}) {
  openPdf.mockResolvedValue(pdf as unknown as Pdf)
  const api = fakeApi({ ...BASE, [GET]: ok(aDocument(changes)), ...more })
  return { api, ...renderApp(PAGE) }
}

const button = (name: string) => screen.findByRole('button', { name })
const box = () => screen.findByRole<HTMLInputElement>('textbox', { name: /^Página/ })
const link = (name: string) => screen.findByRole<HTMLAnchorElement>('link', { name })
const position = () => screen.findByText(/^Página \d+ de \d+$/)

beforeEach(() => void openPdf.mockReset())

test('AC-019: se abre por lo encontrado, con sus palabras, y nada de eso queda escrito', async () => {
  const matches = [
    {
      source: 'page' as const,
      page: 42,
      fragments: [
        { text: 'par de ', is_match: false },
        { text: 'apriete', is_match: true },
        { text: ' de la ', is_match: false },
        { text: 'Culata', is_match: true },
      ],
    },
    { source: 'page' as const, page: 50, fragments: [{ text: 'apriete', is_match: true }] },
  ]
  openPdf.mockResolvedValue(aPdf(60) as unknown as Pdf)
  fakeApi({
    ...BASE,
    [SEARCH]: aPage([aFound({}, { match_count: 2, matches })]),
    'POST /vehicle-searches?limit=3&offset=0': aPage([]),
    'POST /customer-searches?limit=3&offset=0': aPage([]),
    [GET]: ok(aDocument()),
  })
  const { user, path, router } = renderApp()
  await user.type(await screen.findByRole('searchbox'), 'apriete culata{Enter}')
  await user.click(await screen.findByRole('link', { name: /^pág\. 42/ }))
  expect((await box()).value).toBe('42')
  expect(path()).toBe(PAGE)
  expect(opened()).toMatchObject({ page: 42, words: ['apriete', 'Culata'] })
  const left = JSON.stringify(router.state.location) + document.title
  expect(left).not.toMatch(/apriete|culata|Manual/i)

  await user.click(await button('Volver'))
  expect(await screen.findByRole<HTMLInputElement>('searchbox')).toHaveProperty(
    'value',
    'apriete culata',
  )
})

test('desde la ficha se abre por la primera, sin nada marcado', async () => {
  const { api } = openViewer()
  await box()
  expect(await screen.findByRole('heading', { name: 'Manual de taller' })).toBeTruthy()
  expect(opened()).toMatchObject({ page: 1, words: [] })
  // Las partes las pide la web, no pdf.js.
  api.reply(FILE, aServedFile('0123456789'))
  const part = await act(() => opened().parts.bring(opened().signal, [2, 5]))
  expect(new TextDecoder().decode(part.bytes)).toBe('234')
})

test('AC-016: de un Word se ve su versión en PDF', async () => {
  const file = { format: 'docx' as const, size_bytes: 1000, original_name: 'x.docx' }
  const preparation = aPreparation({ has_pdf: true })
  const { api, user } = openViewer(aPdf(3), { file, preparation }, { [`${GET}/pdf`]: ok({}) })
  await box()
  await act(() => opened().parts.bring(opened().signal))
  expect(api.sent.at(-1)?.route).toBe(`${GET}/pdf`)
  await user.click(await button('Más opciones'))
  const [other, original] = [await link('Abrir en otra pestaña'), await link('Descargar')]
  expect(other.getAttribute('href')).toBe('/api/v1/documents/documento-1/pdf#page=1')
  expect(other.target).toBe('_blank')
  expect(original.getAttribute('href')).toBe('/api/v1/documents/documento-1/file?download=true')
})

test('AC-020 y AC-404: dice en qué página se está, y se escribe a cuál ir', async () => {
  const pdf = aPdf(60)
  const { user } = openViewer(pdf)
  expect((await position()).textContent).toBe('Página 1 de 60')
  act(() => opened().onPage(17))
  expect((await box()).value).toBe('17')
  expect((await position()).textContent).toBe('Página 17 de 60')

  await user.clear(await box())
  await user.type(await box(), '3x0{Enter}')
  expect(pdf.goTo.mock.calls).toEqual([[30]])
  // Lo que no es una página se deja como estaba.
  await user.clear(await box())
  await user.tab()
  expect(pdf.goTo).toHaveBeenCalledTimes(1)
  expect((await box()).value).toBe('17')
  await user.click(await button('Ampliar'))
  await user.click(await button('Reducir'))
  expect(pdf.zoomBy.mock.calls.flat()).toEqual([1.25, 0.8])
})

test('AC-020: al recargar sigue por la misma página', async () => {
  const { router } = openViewer()
  await box()
  const pages = screen.getByRole('region', { name: 'Páginas' })
  pages.focus()
  act(() => opened().onPage(17))
  await waitFor(() => expect(router.state.location.state).toMatchObject({ page: 17 }))
  expect(router.state.location.pathname).toBe(PAGE)
  // Por eso no se vuelve a abrir el documento, ni se le quita el teclado a quien lo está leyendo.
  expect(document.activeElement).toBe(pages)
  const calls = openPdf.mock.calls.filter(([{ signal }]) => !signal.aborted)
  expect(calls).toHaveLength(1)
})

test.each([
  [60, 'Este documento tiene 60 páginas. Esta es la última.'],
  [1, 'Este documento solo tiene una página.'],
])('AC-121: con %s páginas, una que no existe lo dice', async (pages, text) => {
  const { user } = openViewer(aPdf(pages))
  await user.clear(await box())
  await user.type(await box(), '900{Enter}')
  expect(await screen.findByText(text)).toBeTruthy()
  act(() => opened().onPage(1))
  expect(screen.queryByText(text)).toBeNull()
})

test('AC-020: el índice lleva a cada capítulo, si el documento lo tiene', async () => {
  const chapters = [
    { title: 'Motor', level: 0, target: 'motor' },
    { title: 'Culata', level: 1, target: null },
  ]
  const pdf = aPdf(60, chapters)
  const { user } = openViewer(pdf)
  await box()
  await user.click(await button('Más opciones'))
  await user.click(await button('Índice'))
  const list = within(await screen.findByRole('dialog', { name: 'Índice' }))
  expect(list.getAllByRole('listitem').map((one) => one.textContent)).toEqual(['Motor', 'Culata'])
  // Este no lleva a ningún sitio.
  expect(list.queryByRole('button', { name: 'Culata' })).toBeNull()
  await user.click(list.getByRole('button', { name: 'Motor' }))
  expect(pdf.goToChapter.mock.calls).toEqual([[chapters[0]]])
  expect(screen.queryByRole('dialog')).toBeNull()
})

test('sin índice no se ofrece, y cerrar el visor lo cierra todo', async () => {
  const { user, router } = openViewer()
  await box()
  await user.click(await button('Más opciones'))
  expect(screen.queryByRole('button', { name: 'Índice' })).toBeNull()
  const { signal } = opened()
  await act(() => router.navigate('/'))
  expect(signal.aborted).toBe(true)
})

test('mientras carga dice cuánto ha llegado, hasta que se ve algo', async () => {
  const content = 'x'.repeat(3 * 1024)
  openViewer(aPdf(60), {}, { [FILE]: aServedFile(content) })
  await box()
  expect(screen.getByText(/^Cargando…/).textContent).toBe('Cargando… ')
  await act(() => opened().parts.bring(opened().signal))
  expect(screen.getByText(/^Cargando…/).textContent).toBe('Cargando… 3 KB')
  act(() => opened().onDrawn())
  expect(screen.queryByText(/^Cargando…/)).toBeNull()
  act(() => opened().onBrokenPage(3))
  expect(screen.getByText('La página 3 no se puede mostrar aquí.')).toBeTruthy()
})

test.each([
  ['PasswordException', 'Este PDF tiene contraseña. Ábrelo en otra pestaña.'],
  ['InvalidPDFException', /^No se puede mostrar aquí/],
])('AC-210: con %s lo dice y ofrece otra forma', async (name, text) => {
  openViewer()
  openPdf.mockReset()
  openPdf.mockRejectedValue(Object.assign(new Error('detalle interno'), { name }))
  const alert = within(await screen.findByRole('alert'))
  expect(alert.getByText(text)).toBeTruthy()
  expect(alert.getByRole('link', { name: 'Abrir en otra pestaña' })).toBeTruthy()
  expect(alert.getByRole('link', { name: 'Descargar' })).toBeTruthy()
  expect(screen.queryByText(/detalle interno|^Cargando/)).toBeNull()
})

test('AC-211: una parte que no llega se puede pedir otra vez, y lo que se veía sigue', async () => {
  const { api, user } = openViewer(aPdf(60), {}, { [FILE]: unreachable })
  await box()
  act(() => opened().onDrawn())
  let part!: Promise<unknown>
  act(() => void (part = opened().parts.bring(opened().signal, [0, 3])))
  expect((await screen.findByRole('alert')).textContent).toContain('No hay conexión')
  expect((await box()).value).toBe('1')
  api.reply(FILE, aServedFile('0123456789'))
  await user.click(await button('Volver a intentarlo'))
  await act(() => part)
  expect(screen.queryByRole('alert')).toBeNull()
})

test('AC-211: si termina la sesión, se vuelve a entrar y sigue solo', async () => {
  const { api, user } = openViewer(aPdf(60), {}, { [FILE]: failure(401, 'unauthenticated') })
  await box()
  let part!: Promise<unknown>
  act(() => void (part = opened().parts.bring(opened().signal, [0, 3])))
  const dialog = within(await screen.findByRole('dialog', { name: 'Tu sesión ha terminado' }))
  expect(screen.queryByRole('alert')).toBeNull()
  api.reply(FILE, aServedFile('0123456789'))
  api.reply('POST /sessions', ok(aSession()))
  await user.type(dialog.getByLabelText('Contraseña'), 'una frase inventada{Enter}')
  await act(() => part)
  expect(opened().signal.aborted).toBe(false)
})

test('AC-210: si el documento desaparece, ofrece otra forma en vez de repetir', async () => {
  openViewer(aPdf(60), {}, { [FILE]: failure(404, 'not_found', 'No existe') })
  await box()
  act(() => void opened().parts.bring(opened().signal))
  const alert = within(await screen.findByRole('alert'))
  expect(alert.getByRole('link', { name: 'Descargar' })).toBeTruthy()
  expect(alert.queryByRole('button')).toBeNull()
})

test.each([
  ['txt' as const, 'Este documento se abre en otra pestaña.', 2],
  ['docx' as const, 'Todavía no se puede abrir. Ya puedes descargarlo.', 1],
])('un %s que no se ve aquí se abre o se descarga', async (format, text, links) => {
  openViewer(aPdf(1), { file: { format, size_bytes: 1000, original_name: `x.${format}` } })
  expect(await screen.findByText(text)).toBeTruthy()
  expect(within(screen.getByRole('main')).getAllByRole('link')).toHaveLength(links)
  expect(openPdf).not.toHaveBeenCalled()
})

test('un documento que no existe lo dice, y no intenta abrirlo', async () => {
  openViewer(aPdf(1), {}, { [GET]: failure(404, 'not_found') })
  expect(await screen.findByRole('alert')).toBeTruthy()
  expect(openPdf).not.toHaveBeenCalled()
})

const PHOTO = { file: { format: 'jpg' as const, size_bytes: 1000, original_name: 'x.jpg' } }

/** jsdom no guarda imágenes. */
function fakeObjectUrls() {
  const [create, revoke] = [vi.fn(() => 'blob:foto'), vi.fn()]
  vi.stubGlobal('URL', Object.assign(URL, { createObjectURL: create, revokeObjectURL: revoke }))
  vi.stubGlobal(
    'ResizeObserver',
    class {
      observe() {}
      disconnect() {}
    },
  )
  return revoke
}

test('AC-022: una foto se ve y se amplía, sin hablar de páginas', async () => {
  const revoke = fakeObjectUrls()
  const { user, router } = openViewer(aPdf(1), PHOTO, { [FILE]: aServedFile('foto') })
  const photo = await screen.findByRole<HTMLImageElement>('img', { name: 'Manual de taller' })
  expect(photo.src).toBe('blob:foto')
  expect(screen.getByText(/^Cargando…/)).toBeTruthy()
  fireEvent.load(photo)
  expect(screen.queryByText(/^Cargando…/)).toBeNull()
  await user.click(await button('Ampliar'))
  await user.click(await button('Más opciones'))
  expect(screen.queryByRole('button', { name: 'Índice' })).toBeNull()
  const other = await link('Abrir en otra pestaña')
  expect(other.getAttribute('href')).toBe('/api/v1/documents/documento-1/file')
  expect(screen.queryByText(/página/i)).toBeNull()
  expect(openPdf).not.toHaveBeenCalled()
  await act(() => router.navigate('/'))
  expect(revoke).toHaveBeenCalledWith('blob:foto')
})

test('una foto dañada lo dice y ofrece otra forma', async () => {
  fakeObjectUrls()
  openViewer(aPdf(1), PHOTO, { [FILE]: aServedFile('nada') })
  fireEvent.error(await screen.findByRole('img'))
  expect((await screen.findByRole('alert')).textContent).toContain('No se puede mostrar aquí')
})
