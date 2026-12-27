/** El único sitio que habla con la API. Los errores salen siempre como ApiError (WEB-R005). */

export type ErrorCode =
  | 'validation_error'
  | 'unauthenticated'
  | 'invalid_credentials'
  | 'password_change_required'
  | 'too_many_attempts'
  | 'permission_denied'
  | 'not_found'
  | 'method_not_allowed'
  | 'conflict'
  | 'domain_error'
  | 'file_too_large'
  | 'storage_full'
  | 'service_unavailable'
  | 'internal_error'
  | 'no_connection' // no se ha llegado al servidor
  | 'unreadable_response' // ha respondido algo que no es de la API

interface Failure {
  code: ErrorCode
  message: string
  status: number | null
  details?: Readonly<Record<string, unknown>>
}

export class ApiError extends Error {
  readonly code: ErrorCode
  readonly status: number | null
  readonly details: Readonly<Record<string, unknown>>

  constructor({ code, message, status, details = {} }: Failure) {
    super(message)
    this.name = 'ApiError'
    this.code = code
    this.status = status
    this.details = details
  }

  /** Los campos que no valen, con el nombre que tienen en el formulario: «alias», no «body.alias». */
  get fields(): readonly string[] {
    const { fields } = this.details
    if (!Array.isArray(fields)) return []
    return fields.map((field) => String(field).replace(/^[^.]+\./, ''))
  }

  get requestId(): string | null {
    const id = this.details.request_id
    return typeof id === 'string' ? id : null
  }
}

/** Lo que se pedía no existe, o ya no. */
export function isNotFound(cause: unknown): boolean {
  return toApiError(cause).code === 'not_found'
}

/** La API no atiende a nadie: se está restaurando una copia (OPS-R009). */
export function isRestoring(cause: unknown): boolean {
  const error = toApiError(cause)
  return error.code === 'service_unavailable' && error.details.reason === 'restoring'
}

/** Lo que se pide o se elimina, o `null` si no existe: alguien puede haberse adelantado. */
export async function ifExists<T>(pending: Promise<T>): Promise<T | null> {
  try {
    return await pending
  } catch (cause) {
    if (!isNotFound(cause)) throw cause
    return null
  }
}

const NO_CONNECTION =
  'No hay conexión con el servidor. Comprueba que estás en la red del taller o que Tailscale ' +
  'está activado.'
const UNEXPECTED = 'Algo ha fallado. Si se repite, avisa a quien lleva la instalación.'
const UNEXPECTED_WITH_ID =
  'Algo ha fallado. Si se repite, avisa a quien lleva la instalación y dale este número:'
const MAX_WAIT_MS = 30_000

export type SessionProblem = 'unauthenticated' | 'password_change_required' | 'restoring'
type SessionListener = (problem: SessionProblem) => void
const sessionListeners = new Set<SessionListener>()

/**
 * Avisa cuando la API dice que la sesión ya no sirve, o que no se puede usar mientras se restaura
 * una copia, venga de la pantalla que venga.
 */
export function onSessionProblem(listener: SessionListener): () => void {
  sessionListeners.add(listener)
  return () => sessionListeners.delete(listener)
}

export type Query = Readonly<Record<string, string | number | boolean | undefined>>

export interface RequestOptions {
  query?: Query
  /** Un `Blob` se envía tal cual, con su tipo. Lo demás, en JSON. */
  body?: unknown
  signal?: AbortSignal
}

type Method = 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'

/** `path` va sin `/api/v1`. Si se cancela con `signal`, falla con AbortError, que no es un ApiError. */
export async function request<T>(
  method: Method,
  path: string,
  options: RequestOptions = {},
): Promise<T> {
  return read<T>(await send(method, path, options))
}

export interface UploadOptions {
  signal: AbortSignal
  /** Cuánto se lleva enviado, de 0 a 1. Con 1 ya ha salido todo, y falta que conteste el servidor. */
  onProgress: (sent: number) => void
}

/**
 * Envía un formulario con un fichero. Puede tardar minutos, así que no tiene tope de tiempo. No usa
 * `fetch` porque no dice cuánto lleva. Si se cancela, falla igual que `request`.
 */
export async function upload<T>(path: string, form: FormData, options: UploadOptions): Promise<T> {
  return read<T>(await sendForm(path, form, options))
}

export interface FilePart {
  bytes: Uint8Array<ArrayBuffer>
  /** Lo que mide el fichero entero. */
  total: number
}

export interface DownloadOptions {
  signal: AbortSignal
  /** Desde qué byte y hasta cuál, sin contar el último. Sin ella, el fichero entero. */
  range?: readonly [begin: number, end: number]
  /** Cuántos bytes acaban de llegar. */
  onBytes?: (count: number) => void
}

/**
 * Trae un fichero, o solo una parte. Puede tardar minutos: el tope de tiempo cuenta desde lo último que
 * llegó. Falla igual que `request`.
 */
export async function download(path: string, options: DownloadOptions): Promise<FilePart> {
  const { signal, range, onBytes } = options
  const headers = range && { Range: `bytes=${range[0]}-${range[1] - 1}` }
  return inTime(signal, async (limit) => {
    const response = await fetch(`/api/v1${path}`, {
      headers,
      signal: limit.signal,
      // El servidor ya dice que no se guarde. Sin esto, Chrome pide las partes de una en una.
      cache: 'no-store',
    })
    if (!response.ok) throw await failureOf(response)
    const bytes = await readBytes(response, (count) => {
      limit.restart()
      onBytes?.(count)
    })
    return { bytes, total: totalOf(response) ?? bytes.length }
  })
}

async function readBytes(response: Response, onBytes: (count: number) => void) {
  const pieces: Uint8Array<ArrayBuffer>[] = []
  const reader = response.body?.getReader()
  let piece = await reader?.read()
  while (piece?.value) {
    onBytes(piece.value.length)
    pieces.push(piece.value)
    piece = await reader?.read()
  }
  return joined(pieces)
}

function joined(pieces: readonly Uint8Array[]): Uint8Array<ArrayBuffer> {
  const whole = new Uint8Array(pieces.reduce((size, piece) => size + piece.length, 0))
  let at = 0
  for (const piece of pieces) {
    whole.set(piece, at)
    at += piece.length
  }
  return whole
}

/** «bytes 0-65535/252000000». Si llega el fichero entero, no lo dice. */
function totalOf({ headers }: Response): number | null {
  const total = headers.get('Content-Range')?.split('/')[1]
  return total === undefined ? null : Number(total)
}

async function read<T>(response: Response): Promise<T> {
  if (response.ok) return readBody<T>(response)
  throw await failureOf(response)
}

/** Lo que ha fallado. Si es por la sesión, avisa además a quien la lleva. */
async function failureOf(response: Response): Promise<ApiError> {
  const error = await readError(response)
  const problem = problemOf(error)
  if (problem) for (const listener of sessionListeners) listener(problem)
  return error
}

function problemOf(error: ApiError): SessionProblem | null {
  if (error.code === 'unauthenticated' || error.code === 'password_change_required') {
    return error.code
  }
  return isRestoring(error) ? 'restoring' : null
}

function send(
  method: Method,
  path: string,
  { query, body, signal }: RequestOptions,
): Promise<Response> {
  const url = `/api/v1${path}${toSearch(query)}`
  return inTime(signal, (limit) => fetch(url, { method, ...toContent(body), signal: limit.signal }))
}

interface Limit {
  signal: AbortSignal
  /** El tiempo empieza a contar otra vez. */
  restart: () => void
}

/** Con un tope de tiempo. Lo que falle sin ser de la API, ni por haberlo cancelado, es la conexión. */
async function inTime<T>(
  signal: AbortSignal | undefined,
  work: (limit: Limit) => Promise<T>,
): Promise<T> {
  const cancel = new AbortController()
  const forward = () => cancel.abort()
  if (signal?.aborted) forward()
  signal?.addEventListener('abort', forward)
  let timeout = setTimeout(forward, MAX_WAIT_MS)
  const restart = () => {
    clearTimeout(timeout)
    timeout = setTimeout(forward, MAX_WAIT_MS)
  }
  try {
    return await work({ signal: cancel.signal, restart })
  } catch (cause) {
    if (signal?.aborted || cause instanceof ApiError) throw cause
    throw noConnection()
  } finally {
    clearTimeout(timeout)
    signal?.removeEventListener('abort', forward)
  }
}

function sendForm(path: string, form: FormData, options: UploadOptions): Promise<Response> {
  const { signal, onProgress } = options
  return new Promise((resolve, reject) => {
    signal.throwIfAborted()
    const sending = new XMLHttpRequest()
    sending.open('POST', `/api/v1${path}`)
    sending.upload.onprogress = ({ loaded, total }) => onProgress(total === 0 ? 0 : loaded / total)
    sending.upload.onload = () => onProgress(1)
    sending.onload = () => resolve(new Response(sending.responseText, { status: sending.status }))
    sending.onerror = () => reject(noConnection())
    sending.onabort = () => reject(new DOMException('Se ha cancelado', 'AbortError'))
    signal.addEventListener('abort', () => sending.abort(), { once: true })
    sending.send(form)
  })
}

function toContent(body: unknown): Pick<RequestInit, 'headers' | 'body'> {
  if (body === undefined) return {}
  if (body instanceof Blob) return { headers: { 'Content-Type': body.type }, body }
  return { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }
}

function toSearch(query: Query = {}): string {
  const params = new URLSearchParams()
  for (const [name, value] of Object.entries(query)) {
    if (value !== undefined) params.set(name, String(value))
  }
  return params.size ? `?${params}` : ''
}

async function readBody<T>(response: Response): Promise<T> {
  // Quien pide algo que responde 204 lo pide con T = void.
  if (response.status === 204) return undefined as T
  try {
    return (await response.json()) as T
  } catch {
    throw unreadable(response.status)
  }
}

async function readError(response: Response): Promise<ApiError> {
  const body: unknown = await response.json().catch(() => null)
  const error = isObject(body) ? body.error : null
  if (!isObject(error) || typeof error.code !== 'string') return unreadable(response.status)
  const code = error.code as ErrorCode
  return new ApiError({
    code,
    message: code === 'internal_error' ? UNEXPECTED_WITH_ID : String(error.message),
    status: response.status,
    details: isObject(error.details) ? error.details : {},
  })
}

function noConnection(): ApiError {
  return new ApiError({ code: 'no_connection', message: NO_CONNECTION, status: null })
}

function unreadable(status: number): ApiError {
  return new ApiError({ code: 'unreadable_response', message: UNEXPECTED, status })
}

function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

/** Un dato que la web ya sabe que falta o no vale. Sale junto a su campo, igual que los del servidor. */
export function fieldError(name: string, message: string): ApiError {
  const details = { fields: [`body.${name}`] }
  return new ApiError({ code: 'validation_error', message, status: null, details })
}

/** Para mostrar cualquier fallo, también los que no son de la API. */
export function toApiError(cause: unknown): ApiError {
  if (cause instanceof ApiError) return cause
  return new ApiError({ code: 'unreadable_response', message: UNEXPECTED, status: null })
}
