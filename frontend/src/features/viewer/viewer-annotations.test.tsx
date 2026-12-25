import { act, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, expect, test, vi } from 'vitest'

import type { DocumentResponse } from '../../lib/api-types'
import {
  aDocument,
  anAnnotation,
  ANNOTATIONS,
  aPage,
  aServedFile,
  aSession,
  fakeApi,
  ok,
} from '../../test/fake-api'
import { renderApp } from '../../test/render-app'
import type { Pdf, PdfOptions } from './pdf'

/** pdf.js necesita un navegador de verdad: ir a una página se comprueba con Playwright. */
const openPdf = vi.hoisted(() => vi.fn<(options: PdfOptions) => Promise<Pdf>>())
vi.mock('./pdf', () => ({ openPdf }))

const PAGE = '/documentos/documento-1/ver'
const GET = 'GET /documents/documento-1'
const ADD = 'POST /documents/documento-1/annotations'

const goTo = vi.fn(() => true)

function openViewer(more: Record<string, unknown> = {}, changes: Partial<DocumentResponse> = {}) {
  const api = fakeApi({
    'GET /sessions/current': ok(aSession()),
    [GET]: ok(aDocument(changes)),
    ...(more as object),
  })
  return { api, ...renderApp(PAGE) }
}

const button = (name: string | RegExp) => screen.findByRole('button', { name })
const notes = async () => within(await screen.findByRole('dialog', { name: 'Anotaciones' }))
/** Lo que avisa pdf.js al deslizar hasta otra página. */
const slideTo = (page: number) => act(() => openPdf.mock.lastCall![0].onPage(page))

beforeEach(() => {
  goTo.mockClear()
  openPdf.mockReset()
  const pdf = { pages: 60, chapters: () => Promise.resolve([]), goTo }
  openPdf.mockResolvedValue(pdf as never as Pdf)
})

test('AC-023: el botón dice cuántas hay, y un toque en la página de una lleva a ella', async () => {
  const list = aPage([anAnnotation(), anAnnotation({ id: 'b', text: 'Aquí', page: 42 })])
  const { user } = openViewer({ [ANNOTATIONS]: list })
  await user.click(await button('Anotaciones: 2'))
  await user.click(await (await notes()).findByRole('button', { name: 'pág. 42' }))
  expect(goTo.mock.calls).toEqual([[42]])
  expect(screen.queryByRole('dialog')).toBeNull()
})

test('AC-023: una nueva ya trae la página que se está viendo', async () => {
  const saved = anAnnotation({ page: 42, text: 'Par de 90' })
  const { api, user } = openViewer({ [ADD]: ok(saved, 201) })
  await user.click(await button('Anotaciones'))
  slideTo(42)
  const window = await notes()
  await user.click(await window.findByRole('button', { name: 'Añadir anotación' }))
  expect(window.getByRole('textbox', { name: 'Página' })).toHaveProperty('value', '42')
  await user.type(window.getByRole('textbox', { name: 'Texto' }), 'Par de 90')
  await user.click(window.getByRole('button', { name: 'Guardar' }))
  expect(await window.findByText('Par de 90')).toBeTruthy()
  expect(api.sent.at(-1)).toEqual({ route: ADD, body: { text: 'Par de 90', page: 42 } })
  await user.click(window.getByRole('button', { name: 'Cerrar' }))
  expect(await button('Anotaciones: 1')).toBeTruthy()
})

test('AC-127: a medias, se puede cerrar, cambiar de página y seguir; al salir se pregunta', async () => {
  const { user, router, path } = openViewer()
  await user.click(await button('Anotaciones'))
  await user.click(await button('Añadir anotación'))
  await user.type((await notes()).getByRole('textbox', { name: 'Texto' }), 'A medias')
  await user.click((await notes()).getByRole('button', { name: 'Cerrar' }))

  // Apuntar la página en el historial no es salir.
  slideTo(12)
  await waitFor(() => expect(router.state.location.state).toMatchObject({ page: 12 }))
  expect(screen.queryByRole('dialog')).toBeNull()
  await user.click(await button('Anotaciones'))
  const window = await notes()
  expect(window.getByRole('textbox', { name: 'Texto' })).toHaveProperty('value', 'A medias')
  expect(window.getByRole('textbox', { name: 'Página' })).toHaveProperty('value', '1')

  await user.click(window.getByRole('button', { name: 'Cerrar' }))
  await user.click(await button('Volver'))
  const leaving = within(await screen.findByRole('dialog', { name: '¿Salir sin guardar?' }))
  await user.click(leaving.getByRole('button', { name: 'Salir sin guardar' }))
  await waitFor(() => expect(path()).toBe('/documentos/documento-1'))
})

test('sin nada escrito, al cerrar no queda nada a medias', async () => {
  const { user } = openViewer()
  await user.click(await button('Anotaciones'))
  await user.click(await button('Añadir anotación'))
  await user.click((await notes()).getByRole('button', { name: 'Cerrar' }))
  await user.click(await button('Anotaciones'))
  expect(await (await notes()).findByText('Aún no hay ninguna.')).toBeTruthy()
})

test('AC-022: en una foto nada habla de páginas', async () => {
  vi.stubGlobal('URL', Object.assign(URL, { createObjectURL: () => 'x', revokeObjectURL() {} }))
  const file = { format: 'jpg', size_bytes: 10, original_name: 'foto.jpg' } as const
  const { user } = openViewer({ [`${GET}/file`]: aServedFile('foto') }, { file })
  await user.click(await button('Anotaciones'))
  await user.click(await button('Añadir anotación'))
  expect((await notes()).getByRole('textbox', { name: 'Texto' })).toBeTruthy()
  expect((await notes()).queryByRole('textbox', { name: 'Página' })).toBeNull()
})
