import { afterEach, beforeEach, expect, test, vi } from 'vitest'

import { failure, fakeApi, noContent, ok, unreachable, UPLOAD } from '../test/fake-api'
import { ApiError, onSessionProblem, request, toApiError, upload } from './api'

const fail = (promise: Promise<unknown>) =>
  promise.then(
    () => expect.unreachable('tenía que fallar'),
    (error: ApiError) => error,
  )

beforeEach(() => void vi.useFakeTimers())
afterEach(() => void vi.useRealTimers())

test('devuelve lo que contesta la API', async () => {
  fakeApi({ 'GET /vehicles?archived=true&limit=5': ok({ total: 0 }) })
  const query = { archived: true, limit: 5, model_id: undefined }
  expect(await request('GET', '/vehicles', { query })).toEqual({ total: 0 })
})

test('envía el cuerpo en JSON', async () => {
  const api = fakeApi({ 'POST /vehicle-searches': ok({ items: [] }) })
  await request('POST', '/vehicle-searches', { body: { text: 'ibiza' } })
  expect(api.sent[0]?.body).toEqual({ text: 'ibiza' })
})

test('envía una foto tal cual, con su tipo', async () => {
  const api = fakeApi({ 'PUT /vehicles/1/photo': ok({}) })
  const photo = new Blob(['x'], { type: 'image/jpeg' })
  await request('PUT', '/vehicles/1/photo', { body: photo })
  expect(api.sent[0]?.body).toBe(photo)
  const [, sent] = vi.mocked(fetch).mock.calls[0]!
  expect(sent?.headers).toEqual({ 'Content-Type': 'image/jpeg' })
})

test('sin contenido no intenta leerlo', async () => {
  fakeApi({ 'DELETE /sessions/current': noContent() })
  expect(await request('DELETE', '/sessions/current')).toBeUndefined()
})

test('un error lleva su mensaje y sus campos, con el nombre del formulario', async () => {
  const details = { fields: ['body.alias', 'query.limit'] }
  fakeApi({ 'POST /vehicles': failure(422, 'validation_error', 'El alias no vale', details) })
  const error = await fail(request('POST', '/vehicles', { body: {} }))
  expect(error).toMatchObject({
    code: 'validation_error',
    status: 422,
    message: 'El alias no vale',
  })
  expect(error.fields).toEqual(['alias', 'limit'])
  expect(error.requestId).toBeNull()
})

test('un error inesperado da el identificador y no el mensaje interno', async () => {
  const details = { request_id: 'a1b2' }
  fakeApi({ 'GET /vehicles': failure(500, 'internal_error', 'Error interno', details) })
  const error = await fail(request('GET', '/vehicles'))
  expect(error.requestId).toBe('a1b2')
  expect(error.message).toContain('dale este número')
})

test.each([
  ['una página de nginx', new Response('<html>502</html>', { status: 502 })],
  ['un JSON que no es de la API', ok({ detail: 'x' }, 500)],
  ['un acierto que no se puede leer', new Response('<html></html>', { status: 200 })],
])('%s no es de la API', async (_, response) => {
  fakeApi({ 'GET /vehicles': response })
  const error = await fail(request('GET', '/vehicles'))
  expect(error.code).toBe('unreadable_response')
  expect(error.message).not.toContain('número')
})

test('sin conexión dice qué comprobar', async () => {
  fakeApi({ 'GET /vehicles': unreachable })
  const error = await fail(request('GET', '/vehicles'))
  expect(error.code).toBe('no_connection')
  expect(error.message).toContain('Tailscale')
})

/** Un servidor que no contesta nunca, y que se entera de si lo dejan. */
function silentServer() {
  const fetch = (_: string, { signal }: RequestInit) =>
    new Promise((_, reject) =>
      signal?.addEventListener('abort', () => reject(new DOMException('', 'AbortError'))),
    )
  vi.stubGlobal('fetch', vi.fn(fetch))
}

test('si el servidor no contesta en 30 segundos, es que no hay conexión', async () => {
  silentServer()
  const pending = fail(request('GET', '/vehicles'))
  await vi.advanceTimersByTimeAsync(30_000)
  expect((await pending).code).toBe('no_connection')
})

test('lo que se cancela no es un fallo que haya que contar', async () => {
  silentServer()
  const cancel = new AbortController()
  const pending = fail(request('GET', '/vehicles', { signal: cancel.signal }))
  cancel.abort()
  const error: Error = await pending
  expect(error).not.toBeInstanceOf(ApiError)
  expect(error.name).toBe('AbortError')
})

test('avisa de los problemas con la sesión, y solo de esos', async () => {
  fakeApi({
    'GET /vehicles': failure(401, 'unauthenticated'),
    'GET /documents': failure(403, 'password_change_required'),
    'POST /sessions': failure(401, 'invalid_credentials'),
  })
  const listener = vi.fn()
  const stop = onSessionProblem(listener)
  await fail(request('GET', '/vehicles'))
  await fail(request('GET', '/documents'))
  await fail(request('POST', '/sessions'))
  expect(listener.mock.calls).toEqual([['unauthenticated'], ['password_change_required']])
  stop()
  await fail(request('GET', '/vehicles'))
  expect(listener).toHaveBeenCalledTimes(2)
})

test('cualquier otro fallo también se puede mostrar', () => {
  const error = toApiError(new Error('detalle interno'))
  expect(error.message).not.toContain('detalle interno')
  expect(toApiError(error)).toBe(error)
})

/** Envía un formulario con un fichero, y deja ver qué dice de cuánto lleva. */
function send() {
  const cancel = new AbortController()
  const onProgress = vi.fn()
  const form = new FormData()
  form.append('title', 'Frenos')
  const pending = upload('/documents', form, { signal: cancel.signal, onProgress })
  return { cancel, onProgress, form, pending }
}

/** Contesta cuando se le dice. */
function slowReply() {
  let answer: (response: Response) => void = () => undefined
  const reply = () => new Promise<Response>((resolve) => (answer = resolve))
  return { reply, answer: (response: Response) => answer(response) }
}

test('un fichero se envía tal cual, dice cuánto lleva y no tiene tope de tiempo', async () => {
  const slow = slowReply()
  const api = fakeApi({ [UPLOAD]: slow.reply })
  const { onProgress, form, pending } = send()
  expect(api.sent).toEqual([{ route: UPLOAD, body: form }])
  api.lastUpload()?.progress(0.25)
  await vi.advanceTimersByTimeAsync(10 * 60_000)
  api.lastUpload()?.progress(1)
  expect(onProgress.mock.calls.flat()).toEqual([0.25, 1, 1])
  slow.answer(ok({ id: 'nuevo' }, 201))
  expect(await pending).toEqual({ id: 'nuevo' })
})

test('los errores de un envío son como los demás', async () => {
  const listener = vi.fn()
  const stop = onSessionProblem(listener)
  const api = fakeApi({ [UPLOAD]: failure(401, 'unauthenticated') })
  expect((await fail(send().pending)).code).toBe('unauthenticated')
  expect(listener).toHaveBeenCalledWith('unauthenticated')
  stop()
  api.reply(UPLOAD, new Response('<html>413</html>', { status: 413 }))
  expect(await fail(send().pending)).toMatchObject({ code: 'unreadable_response', status: 413 })
  api.reply(UPLOAD, unreachable)
  expect((await fail(send().pending)).code).toBe('no_connection')
})

test('un envío que se cancela se corta, y tampoco es un fallo que contar', async () => {
  const slow = slowReply()
  const api = fakeApi({ [UPLOAD]: slow.reply })
  const { cancel, pending } = send()
  const failed = fail(pending)
  cancel.abort()
  const error: Error = await failed
  expect(error.name).toBe('AbortError')
  expect(api.lastUpload()?.isAborted).toBe(true)

  // Si ya estaba cancelado, no llega a salir.
  const sent = api.sent.length
  const late = upload('/documents', new FormData(), {
    signal: cancel.signal,
    onProgress: vi.fn(),
  })
  expect((await fail(late)).name).toBe('AbortError')
  expect(api.sent).toHaveLength(sent)
})
