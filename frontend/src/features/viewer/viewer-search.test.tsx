import { act, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, expect, test, vi } from 'vitest'

import type { DocumentResponse, MatchResponse } from '../../lib/api-types'
import {
  aDocument,
  aFound,
  aPage,
  aPreparation,
  aServedFile,
  aSession,
  failure,
  fakeApi,
  ok,
  unreachable,
} from '../../test/fake-api'
import { renderApp } from '../../test/render-app'
import type { Pdf, PdfOptions } from './pdf'

/** pdf.js necesita un navegador de verdad: lo que se marca se comprueba con Playwright. */
const openPdf = vi.hoisted(() => vi.fn<(options: PdfOptions) => Promise<Pdf>>())
vi.mock('./pdf', () => ({ openPdf }))

const PAGE = '/documentos/documento-1/ver'
const GET = 'GET /documents/documento-1'
const LOOK = 'POST /documents/documento-1/searches?limit=50&offset='
const NAME = 'Buscar en este documento'
const BASE = { 'GET /sessions/current': ok(aSession()) }

const goToFound = vi.fn(() => true)
const aPdf = () =>
  ({ pages: 60, chapters: () => Promise.resolve([]), goTo: () => true, goToFound }) as never as Pdf

function aPlace(page: number | null, word: string, source: MatchResponse['source'] = 'page') {
  const fragments = [
    { text: `En la ${page ?? 'nota'}, `, is_match: false },
    { text: word, is_match: true },
  ]
  return { source, page, fragments } satisfies MatchResponse
}

function openViewer(places: Record<string, unknown>, changes: Partial<DocumentResponse> = {}) {
  const api = fakeApi({ ...BASE, [GET]: ok(aDocument(changes)), ...(places as object) })
  return { api, ...renderApp(PAGE) }
}

const opener = () => screen.findByRole<HTMLButtonElement>('button', { name: NAME })
const dialog = async () => within(await screen.findByRole('dialog', { name: 'Buscar dentro' }))
const texts = (items: HTMLElement[]) => items.map((one) => one.textContent)

beforeEach(() => {
  goToFound.mockClear()
  openPdf.mockReset()
  openPdf.mockResolvedValue(aPdf())
})

const PLACES = [
  aPlace(null, 'culata', 'annotation'),
  aPlace(42, 'culata'),
  aPlace(42, 'culata', 'annotation'),
  aPlace(50, 'Culatas'),
]

/** Busca «par culata» en todos los documentos, y abre lo que ha salido en la página 42. */
async function comeFromSearch() {
  const found = aFound({}, { match_count: 4, matches: [PLACES[1]!] })
  const api = fakeApi({
    ...BASE,
    [GET]: ok(aDocument()),
    'POST /document-searches?limit=20&offset=0': aPage([found]),
    'POST /vehicle-searches?limit=3&offset=0': aPage([]),
    'POST /customer-searches?limit=3&offset=0': aPage([]),
    [`${LOOK}0`]: aPage(PLACES),
  })
  const app = renderApp()
  await app.user.type(await screen.findByRole('searchbox'), 'par culata{Enter}')
  await app.user.click(await screen.findByRole('link', { name: /^pág\. 42/ }))
  await app.user.click(await opener())
  return { api, ...app }
}

test('AC-021: si se llega de una búsqueda ya trae sus palabras, y un toque lleva a cada sitio', async () => {
  const { user, router } = await comeFromSearch()
  const window = await dialog()
  expect(window.getByRole('searchbox')).toHaveProperty('value', 'par culata')
  expect(await window.findByText('4 resultados')).toBeTruthy()
  expect(texts(window.getAllByRole('listitem'))).toEqual([
    'Anotación: En la nota, culata',
    'pág. 42En la 42, culata',
    'pág. 42Anotación: En la 42, culata',
    'pág. 50En la 50, Culatas',
  ])
  // La que no dice en qué página está no lleva a ningún sitio.
  expect(window.queryByRole('button', { name: /En la nota/ })).toBeNull()

  await user.click(window.getByRole('button', { name: /^pág\. 50/ }))
  expect(goToFound.mock.calls).toEqual([[50, ['culata', 'Culatas']]])
  expect(screen.queryByRole('dialog')).toBeNull()
  const left = JSON.stringify(router.state.location) + document.title
  expect(left).not.toMatch(/culata/i)
})

test('al volver a abrirla sigue donde estaba, sin pedirlo otra vez', async () => {
  const { api, user } = await comeFromSearch()
  await user.click(await (await dialog()).findByRole('button', { name: /^pág\. 50/ }))
  await user.click(await opener())
  const last = (await dialog()).getByRole('button', { name: /^pág\. 50/ })
  expect(document.activeElement).toBe(last)
  expect(last.getAttribute('aria-current')).toBe('true')
  const looked = api.sent.filter(({ route }) => route.startsWith(LOOK))
  expect(looked.map(({ body }) => body)).toEqual([{ text: 'par culata' }])
})

test('sin venir de una búsqueda se empieza escribiendo, y no pide nada hasta entonces', async () => {
  const { api, user } = openViewer({ [`${LOOK}0`]: aPage([aPlace(3, 'retén')]) })
  await user.click(await opener())
  const window = await dialog()
  const input = window.getByRole<HTMLInputElement>('searchbox')
  await waitFor(() => expect(document.activeElement).toBe(input))
  await user.type(input, '  {Enter}')
  expect(api.sent.some(({ route }) => route.startsWith(LOOK))).toBe(false)
  expect(window.queryByRole('listitem')).toBeNull()

  await user.type(input, 'reten {Enter}')
  expect((await window.findByText('1 resultado')).getAttribute('role')).toBe('status')
  expect(api.sent.at(-1)?.body).toEqual({ text: 'reten' })
  // En un móvil, el teclado taparía los resultados.
  expect(document.activeElement).toBe(window.getByRole('region', { name: 'Resultados' }))
})

test('otra búsqueda quita lo anterior, y si no hay nada lo dice', async () => {
  const { api, user } = openViewer({ [`${LOOK}0`]: aPage([aPlace(3, 'retén')]) })
  await user.click(await opener())
  const window = await dialog()
  await user.type(window.getByRole('searchbox'), 'reten{Enter}')
  await window.findByRole('listitem')

  api.reply(`${LOOK}0`, aPage([]))
  await user.type(window.getByRole('searchbox'), ' x{Enter}')
  expect(await window.findByText('Nada con esas palabras en este documento.')).toBeTruthy()
  expect(window.queryByRole('listitem')).toBeNull()
  expect(window.queryByText(/no se ha leído entero/)).toBeNull()
})

test.each([
  ['se está leyendo', aPreparation({ state: 'pending' })],
  ['ha fallado', aPreparation({ state: 'failed' })],
  ['se ha leído solo una parte', aPreparation({ is_partial: true })],
  ['no se le ha encontrado texto', aPreparation({ has_text: false })],
])('si %s, avisa de que puede faltar algo', async (_, preparation) => {
  const { user } = openViewer({ [`${LOOK}0`]: aPage([]) }, { preparation })
  await user.click(await opener())
  const window = await dialog()
  await user.type(window.getByRole('searchbox'), 'reten{Enter}')
  expect(await window.findByText(/^Su texto no se ha leído entero/)).toBeTruthy()
})

test('API-R004: con «Ver más» llegan los siguientes, y se marcan también sus palabras', async () => {
  const first = Array.from({ length: 50 }, (_, index) => aPlace(index + 1, 'par'))
  const { user } = openViewer({
    [`${LOOK}0`]: aPage(first, 51),
    [`${LOOK}50`]: aPage([aPlace(51, 'pares')], 51),
  })
  await user.click(await opener())
  const window = await dialog()
  await user.type(window.getByRole('searchbox'), 'par{Enter}')
  await user.click(await window.findByRole('button', { name: 'Ver más' }))
  const last = await window.findByRole('button', { name: /^pág\. 51/ })
  expect(document.activeElement).toBe(last)
  expect(window.queryByRole('button', { name: 'Ver más' })).toBeNull()
  await user.click(last)
  expect(goToFound.mock.calls).toEqual([[51, ['par', 'pares']]])
})

test('lo que no se puede buscar se dice junto a la caja', async () => {
  const wrong = failure(422, 'validation_error', 'Escribe alguna letra o número', {
    fields: ['body.text'],
  })
  const { user } = openViewer({ [`${LOOK}0`]: wrong })
  await user.click(await opener())
  const window = await dialog()
  const input = window.getByRole('searchbox')
  await user.type(input, '¿?{Enter}')
  expect(await window.findByText('Escribe alguna letra o número')).toBeTruthy()
  await waitFor(() => expect(document.activeElement).toBe(input))
  expect(window.queryByRole('alert')).toBeNull()
})

test('AC-201: sin conexión se puede repetir', async () => {
  const { api, user } = openViewer({ [`${LOOK}0`]: unreachable })
  await user.click(await opener())
  const window = await dialog()
  await user.type(window.getByRole('searchbox'), 'reten{Enter}')
  expect((await window.findByRole('alert')).textContent).toContain('No hay conexión')
  api.reply(`${LOOK}0`, aPage([aPlace(3, 'retén')]))
  await user.click(window.getByRole('button', { name: 'Volver a intentarlo' }))
  expect(await window.findByText('1 resultado')).toBeTruthy()
})

test('hasta que no está abierto no se puede buscar', async () => {
  let open!: (pdf: Pdf) => void
  openPdf.mockReset()
  openPdf.mockReturnValue(new Promise((resolve) => (open = resolve)))
  openViewer({})
  expect((await opener()).disabled).toBe(true)
  await waitFor(() => expect(openPdf).toHaveBeenCalled())
  await act(async () => open(aPdf()))
  expect((await opener()).disabled).toBe(false)
})

test('AC-022: en una foto no se ofrece', async () => {
  vi.stubGlobal('URL', Object.assign(URL, { createObjectURL: () => '', revokeObjectURL: () => {} }))
  const file = { format: 'jpg' as const, size_bytes: 1000, original_name: 'x.jpg' }
  openViewer({ [`${GET}/file`]: aServedFile('foto') }, { file })
  expect(await screen.findByRole('button', { name: 'Más opciones' })).toBeTruthy()
  expect(screen.queryByRole('button', { name: NAME })).toBeNull()
})
