import { screen, waitFor, within } from '@testing-library/react'
import { expect, test } from 'vitest'

import type { AnnotationResponse, DocumentResponse, Role } from '../../lib/api-types'
import {
  aDocument,
  anAnnotation,
  ANNOTATIONS,
  aPage,
  aSession,
  failure,
  fakeApi,
  noContent,
  ok,
  unreachable,
} from '../../test/fake-api'
import { renderApp } from '../../test/render-app'

const PAGE = '/documentos/documento-1'
const ADD = 'POST /documents/documento-1/annotations'
const CHANGE = 'PATCH /documents/documento-1/annotations/anotacion-1'
const REMOVE = 'DELETE /documents/documento-1/annotations/anotacion-1'

interface Setup {
  notes?: AnnotationResponse[]
  document?: Partial<DocumentResponse>
  role?: Role
  more?: Record<string, unknown>
}

/** La ficha de un documento, con esas anotaciones y esa cuenta. */
function openSheet({ notes = [], document = {}, role = 'user', more = {} }: Setup = {}) {
  const session = aSession()
  const api = fakeApi({
    'GET /sessions/current': ok({ ...session, account: { ...session.account, role } }),
    'GET /documents/documento-1': ok(aDocument(document)),
    [ANNOTATIONS]: aPage(notes),
    ...(more as object),
  })
  const writes = () => api.sent.filter(({ route }) => !route.startsWith('GET'))
  return { api, writes, ...renderApp(PAGE) }
}

const button = (name: string) => screen.findByRole('button', { name })
const text = () => screen.findByRole<HTMLTextAreaElement>('textbox', { name: 'Texto' })
const page = () => screen.findByRole<HTMLInputElement>('textbox', { name: 'Página' })
const dialog = async (name: string) => within(await screen.findByRole('dialog', { name }))
const note = async (words: string) => (await screen.findByText(words)).closest('li')!

test('AC-023: se ven con su página, quién las escribió y cuándo, y son siempre texto', async () => {
  const { user, router } = openSheet({
    notes: [
      anAnnotation({ id: 'a', text: '<b>Ojo</b>', updated_at: '2026-12-24T10:00:00Z' }),
      anAnnotation({ id: 'b', text: 'El par es 90', page: 42, author: 'paco', is_own: false }),
    ],
  })
  const first = await note('<b>Ojo</b>')
  expect(first.textContent).toContain(
    'lola, 22 de diciembre de 2026. Corregida el 24 de diciembre de 2026',
  )
  expect(first.textContent).not.toContain('pág.')
  expect((await note('El par es 90')).textContent).toContain('paco, 22 de diciembre de 2026')
  await user.click(screen.getByRole('link', { name: 'pág. 42' }))
  expect(router.state.location.pathname).toBe(`${PAGE}/ver`)
  expect(router.state.location.state).toMatchObject({ page: 42 })
})

test('AC-023: una nueva sale en su sitio, y el teclado se queda en ella', async () => {
  const saved = anAnnotation({ id: 'c', text: 'Junta nueva', page: 7 })
  const { user, writes } = openSheet({
    notes: [anAnnotation({ page: 3 }), anAnnotation({ id: 'z', text: 'La última', page: 9 })],
    more: { [ADD]: ok(saved, 201) },
  })
  await user.click(await button('Añadir anotación'))
  await waitFor(async () => expect(document.activeElement).toBe(await text()))
  await user.type(await text(), 'Junta nueva')
  await user.type(await page(), '7')
  await user.click(await button('Guardar'))
  const added = await note('Junta nueva')
  await waitFor(() => expect(document.activeElement).toBe(added))
  expect(writes()).toEqual([{ route: ADD, body: { text: 'Junta nueva', page: 7 } }])
  expect([...added.parentElement!.children].indexOf(added)).toBe(1)
  expect(screen.queryByRole('textbox')).toBeNull()
})

test('al corregir solo se envía lo que ha cambiado, y sin cambios, nada', async () => {
  const before = anAnnotation({ page: 42 })
  const { user, writes } = openSheet({
    notes: [before],
    more: { [CHANGE]: ok({ ...before, page: null }) },
  })
  await user.click(await button('Corregir'))
  expect(await text()).toHaveProperty('value', 'El par correcto es 90 Nm')
  await user.click(await button('Guardar'))
  expect(await button('Corregir')).toBeTruthy()
  expect(writes()).toEqual([])

  await user.click(await button('Corregir'))
  await user.clear(await page())
  await user.click(await button('Guardar'))
  await waitFor(() => expect(screen.queryByText(/pág\./)).toBeNull())
  expect(writes()).toEqual([{ route: CHANGE, body: { page: null } }])
})

test('AC-122: solo se ofrece lo que esta cuenta puede hacer con cada una', async () => {
  const foreign = anAnnotation({ is_own: false, author: 'paco' })
  openSheet({ notes: [foreign] })
  await note(foreign.text)
  expect(screen.queryByRole('button', { name: /Corregir|Borrar/ })).toBeNull()
})

test('DOC-R015: el responsable borra la de otra persona, pero no la corrige', async () => {
  const foreign = anAnnotation({ is_own: false, author: 'paco' })
  const { user, writes } = openSheet({
    notes: [foreign],
    role: 'owner',
    more: { [REMOVE]: noContent() },
  })
  await user.click(await button('Borrar'))
  expect(screen.queryByRole('button', { name: 'Corregir' })).toBeNull()
  const question = await dialog('¿Borrar la anotación?')
  expect(writes()).toEqual([])
  await user.click(question.getByRole('button', { name: 'Borrar anotación' }))
  expect(await screen.findByText('Aún no hay ninguna.')).toBeTruthy()
  expect(writes().map(({ route }) => route)).toEqual([REMOVE])
  await waitFor(async () => expect(document.activeElement).toBe(await button('Añadir anotación')))
})

test('borrar una que ya no está no es un fallo, y otro sí se dice', async () => {
  const { api, user } = openSheet({
    notes: [anAnnotation()],
    more: { [REMOVE]: unreachable },
  })
  await user.click(await button('Borrar'))
  const question = await dialog('¿Borrar la anotación?')
  await user.click(question.getByRole('button', { name: 'Borrar anotación' }))
  expect((await question.findByRole('alert')).textContent).toMatch(/conexión/)
  api.reply(REMOVE, failure(404, 'not_found', 'No se encontró la anotación'))
  await user.click(question.getByRole('button', { name: 'Borrar anotación' }))
  expect(await screen.findByText('Aún no hay ninguna.')).toBeTruthy()
})

test('AC-128: si alguien la borra mientras se corrige, lo escrito se puede guardar como nueva', async () => {
  const { user, writes } = openSheet({
    notes: [anAnnotation()],
    more: {
      [CHANGE]: failure(404, 'not_found', 'No se encontró la anotación'),
      [ADD]: ok(anAnnotation({ id: 'nueva', text: 'Son 95 Nm' }), 201),
    },
  })
  await user.click(await button('Corregir'))
  await user.clear(await text())
  await user.type(await text(), 'Son 95 Nm')
  await user.click(await button('Guardar'))
  expect((await screen.findByRole('alert')).textContent).toBe('No se encontró la anotación')
  expect(screen.getByText(/Lo que has escrito sigue aquí/)).toBeTruthy()
  expect(await text()).toHaveProperty('value', 'Son 95 Nm')
  await user.click(await button('Guardar'))
  expect(await note('Son 95 Nm')).toBeTruthy()
  expect(writes().at(-1)).toEqual({ route: ADD, body: { text: 'Son 95 Nm', page: null } })
})

test('una página que no es un número se dice junto a ella, sin enviar nada', async () => {
  const { user, writes } = openSheet()
  await user.click(await button('Añadir anotación'))
  await user.type(await text(), 'Algo')
  await user.type(await page(), 'la 3')
  await user.click(await button('Guardar'))
  expect(await screen.findByText(/^Escribe solo el número/)).toBeTruthy()
  expect(document.activeElement).toBe(await page())
  expect(writes()).toEqual([])
})

test('AC-127: si falla al guardar, el texto sigue ahí, y al salir se pregunta', async () => {
  const { user, path } = openSheet({ more: { [ADD]: unreachable } })
  await user.click(await button('Añadir anotación'))
  await user.type(await text(), 'Sin guardar')
  await user.click(await button('Guardar'))
  expect((await screen.findByRole('alert')).textContent).toMatch(/conexión/)
  await user.click(await button('Volver'))
  const leaving = await dialog('¿Salir sin guardar?')
  await user.click(leaving.getByRole('button', { name: 'Seguir aquí' }))
  expect(await text()).toHaveProperty('value', 'Sin guardar')
  expect(path()).toBe(PAGE)

  await user.click(await button('Cancelar'))
  const question = await dialog('¿Descartar lo escrito?')
  await user.click(question.getByRole('button', { name: 'Descartar' }))
  await waitFor(() => expect(screen.queryByRole('textbox')).toBeNull())
  await user.click(await button('Volver'))
  await waitFor(() => expect(path()).toBe('/'))
})

test('sin nada escrito, cancelar no pregunta', async () => {
  const { user } = openSheet()
  await user.click(await button('Añadir anotación'))
  await user.click(await button('Cancelar'))
  await waitFor(() => expect(screen.queryByRole('textbox')).toBeNull())
  expect(screen.queryByRole('dialog')).toBeNull()
  await waitFor(async () => expect(document.activeElement).toBe(await button('Añadir anotación')))
})

test('AC-123: en uno compartido se recuerda que solo las ve el taller', async () => {
  openSheet({ document: { is_shared: true, is_own: false } })
  expect(await screen.findByText(/^Solo las ve tu taller/)).toBeTruthy()
})

test('de un TXT o una foto no se pregunta la página', async () => {
  const file = { format: 'txt', size_bytes: 10, original_name: 'notas.txt' } as const
  const { user } = openSheet({ document: { file } })
  await user.click(await button('Añadir anotación'))
  expect(await text()).toBeTruthy()
  expect(screen.queryByRole('textbox', { name: 'Página' })).toBeNull()
})

test('si no llegan, la ficha se ve igual y se pueden volver a pedir', async () => {
  const { api, user } = openSheet({ more: { [ANNOTATIONS]: unreachable } })
  expect(await screen.findByRole('heading', { name: 'Manual de taller' })).toBeTruthy()
  api.reply(ANNOTATIONS, aPage([anAnnotation()]))
  await user.click(await button('Volver a intentarlo'))
  expect(await note('El par correcto es 90 Nm')).toBeTruthy()
})
