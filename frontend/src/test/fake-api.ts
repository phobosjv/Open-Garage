import { vi } from 'vitest'

import type { ErrorCode } from '../lib/api'
import type {
  AccountResponse,
  AnnotationResponse,
  CategoryResponse,
  CustomerResponse,
  DocumentResponse,
  FoundDocumentResponse,
  ModelResponse,
  PreparationResponse,
  SessionResponse,
  VehicleResponse,
  WorkshopResponse,
} from '../lib/api-types'

/** Lo que ha pedido la web. */
export interface SentRequest {
  route: string // «POST /sessions»
  /** Una foto o un formulario con un fichero, tal cual. Lo demás, ya leído del JSON. */
  body: unknown
}

export const HOME_VEHICLES = 'GET /vehicles?limit=11'
/** Lo que caduca en todo el taller, en el inicio. */
export const HOME_EXPIRING = 'GET /expiring-documents?limit=5&offset=0'
/** Lo que le sirve a un coche, en su ficha. */
export const SHEET_DOCUMENTS = 'POST /document-searches?limit=10&offset=0'
/** Lo que caduca de `aVehicle`, en su ficha. */
export const SHEET_EXPIRING = 'GET /expiring-documents?vehicle_id=coche-1&limit=5&offset=0'
export const CATEGORIES = 'GET /categories?limit=100&offset=0'
/** Las anotaciones de `aDocument`, en su ficha y en el visor. */
export const ANNOTATIONS = 'GET /documents/documento-1/annotations?limit=100&offset=0'
export const UPLOAD = 'POST /documents'

type Reply = Response | ((sent?: RequestInit) => Response | Promise<Response>)

/** Hace de servidor. Lo que no se le ha enseñado a contestar es un fallo de la prueba. */
export function fakeApi(replies: Record<string, Reply>) {
  const sent: SentRequest[] = []
  // Lo que piden pantallas que salen en muchas pruebas: si no se dice otra cosa, no hay nada.
  const answers = new Map<string, Reply>([
    [HOME_VEHICLES, aPage([])],
    [HOME_EXPIRING, aPage([])],
    [SHEET_DOCUMENTS, aPage([])],
    [SHEET_EXPIRING, aPage([])],
    [CATEGORIES, aPage([])],
    [ANNOTATIONS, aPage([])],
    ...Object.entries(replies),
  ])

  const answer = async (method: string, url: string, init: RequestInit) => {
    const route = `${method} ${url.replace('/api/v1', '')}`
    sent.push({ route, body: readBody(init.body) })
    const reply = answers.get(route)
    if (!reply) throw new Error(`Petición inesperada: ${route}`)
    return reply instanceof Response ? reply.clone() : reply(init)
  }
  const fetch = vi.fn((url: string, init: RequestInit) => answer(init.method ?? 'GET', url, init))
  vi.stubGlobal('fetch', fetch)
  const uploads: FakeUpload[] = []
  vi.stubGlobal('XMLHttpRequest', function () {
    uploads.push(new FakeUpload(answer))
    return uploads.at(-1)
  })

  return {
    sent,
    /** Cambia lo que contesta desde ahora. */
    reply: (route: string, reply: Reply) => answers.set(route, reply),
    /** El último fichero que se está enviando. */
    lastUpload: () => uploads.at(-1),
  }
}

type Answer = (method: string, url: string, init: RequestInit) => Promise<Response>

/** Lo que usa la web de XMLHttpRequest, que es lo único que dice cuánto lleva enviado. */
class FakeUpload {
  readonly upload: Partial<Pick<XMLHttpRequestUpload, 'onprogress' | 'onload'>> = {}
  onload?: () => void
  onerror?: () => void
  onabort?: () => void
  status = 0
  responseText = ''
  isAborted = false
  private target: [method: string, url: string] = ['', '']

  constructor(private readonly answer: Answer) {}

  open(method: string, url: string) {
    this.target = [method, url]
  }

  send(form: FormData) {
    this.answer(...this.target, { body: form })
      .then(async (response) => {
        this.status = response.status
        this.responseText = await response.text()
        if (!this.isAborted) this.onload?.()
      })
      .catch(() => this.onerror?.())
  }

  abort() {
    this.isAborted = true
    this.onabort?.()
  }

  /** Lleva enviada esa parte, de 0 a 1. */
  progress(part: number) {
    const event = { loaded: part * 1000, total: 1000 } as ProgressEvent
    this.upload.onprogress?.call(this as never, event as never)
    if (part === 1) this.upload.onload?.call(this as never, event as never)
  }
}

function readBody(body: RequestInit['body']): unknown {
  if (!body || body instanceof Blob || body instanceof FormData) return body ?? undefined
  return JSON.parse(String(body))
}

export function ok(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status })
}

/** Un fichero que se entrega entero o, si se pide con `Range`, por partes. Como la API. */
export function aServedFile(content: string) {
  return (sent?: RequestInit): Response => {
    const range = new Headers(sent?.headers).get('Range')
    if (range === null) return new Response(content)
    const [begin, last] = range.replace('bytes=', '').split('-').map(Number) as [number, number]
    const part = content.slice(begin, last + 1)
    const about = `bytes ${begin}-${begin + part.length - 1}/${content.length}`
    return new Response(part, { status: 206, headers: { 'Content-Range': about } })
  }
}

export function noContent(): Response {
  return new Response(null, { status: 204 })
}

export function failure(
  status: number,
  code: ErrorCode,
  message = 'Un mensaje del servidor',
  details: Record<string, unknown> = {},
): Response {
  return ok({ error: { code, message, details } }, status)
}

export function unreachable(): never {
  throw new TypeError('Failed to fetch')
}

export function aSession(changes: Partial<SessionResponse> = {}): SessionResponse {
  return {
    account: { id: '9a1e6f0b-2c55-4d0c-8e21-7d4b3a5c6f18', username: 'lola', role: 'user' },
    workshop: { id: '0d3b7c1e-93a4-4f0e-8a55-6b1f0c9e2d47', name: 'Taller Sur' },
    must_change_password: false,
    ...changes,
  }
}

/** La de quien administra la instalación. Su taller es el de `aSession`. */
export function anAdminSession(): SessionResponse {
  return aSession({ account: { id: 'ana', username: 'ana', role: 'admin' } })
}

export function aWorkshop(changes: Partial<WorkshopResponse> = {}): WorkshopResponse {
  return {
    id: 'taller-1',
    name: 'Motos Luz',
    is_active: true,
    created_at: '2026-12-22T10:00:00Z',
    ...changes,
  }
}

export function anAccount(changes: Partial<AccountResponse> = {}): AccountResponse {
  return {
    id: 'paco',
    username: 'paco',
    role: 'owner',
    is_active: true,
    must_change_password: false,
    created_at: '2026-12-22T10:00:00Z',
    ...changes,
  }
}

export function aModel(changes: Partial<ModelResponse> = {}): ModelResponse {
  return {
    id: 'modelo-1',
    kind: 'car',
    brand: 'SEAT',
    name: 'Ibiza',
    year_from: 1999,
    year_to: 2002,
    fuel: 'diesel',
    displacement_cc: 1896,
    power_cv: 90,
    engine_code: null,
    ...changes,
  }
}

export function aVehicle(changes: Partial<VehicleResponse> = {}): VehicleResponse {
  return {
    id: 'coche-1',
    alias: 'Ibiza rojo',
    model: aModel(),
    plate: null,
    vin: null,
    year: null,
    mileage_km: null,
    color: null,
    notes: null,
    customer_id: null,
    photo_url: null,
    is_archived: false,
    created_at: '2026-12-22T10:00:00Z',
    ...changes,
  }
}

export function aCategory(changes: Partial<CategoryResponse> = {}): CategoryResponse {
  return { id: 'motor', name: 'Motor', parent_id: null, is_system: true, ...changes }
}

export function aCustomer(changes: Partial<CustomerResponse> = {}): CustomerResponse {
  return {
    id: 'cliente-1',
    name: 'Marta, la de la Vespa',
    phone: '600000000',
    notes: null,
    created_at: '2026-12-22T10:00:00Z',
    ...changes,
  }
}

export function aDocument(changes: Partial<DocumentResponse> = {}): DocumentResponse {
  return {
    id: 'documento-1',
    title: 'Manual de taller',
    kind: 'manual',
    category_id: 'motor',
    description: null,
    issued_on: null,
    expires_on: null,
    is_general: false,
    brands: [],
    model_ids: [],
    vehicle_ids: [],
    file: { format: 'pdf', size_bytes: 1000, original_name: 'manual.pdf' },
    is_own: true,
    is_shared: false,
    is_trashed: false,
    preparation: aPreparation(),
    created_at: '2026-12-22T10:00:00Z',
    ...changes,
  }
}

export function anAnnotation(changes: Partial<AnnotationResponse> = {}): AnnotationResponse {
  return {
    id: 'anotacion-1',
    page: null,
    text: 'El par correcto es 90 Nm',
    author: 'lola',
    is_own: true,
    created_at: '2026-12-22T10:00:00Z',
    updated_at: null,
    ...changes,
  }
}

export function aPreparation(changes: Partial<PreparationResponse> = {}): PreparationResponse {
  return {
    state: 'ready',
    reason: null,
    has_text: true,
    is_partial: false,
    has_pdf: false,
    ...changes,
  }
}

/** Un documento encontrado. Lo primero es lo que cambia en el documento. */
export function aFound(
  document: Partial<DocumentResponse>,
  changes: Partial<FoundDocumentResponse> = {},
): FoundDocumentResponse {
  return { document: aDocument(document), fit: null, match_count: 0, matches: [], ...changes }
}

/** Un fichero para elegirlo. `size` es lo que dice que mide, si no es verdad. */
export function aFile(name: string, type = 'application/pdf', size?: number): File {
  const file = new File(['x'], name, { type })
  if (size !== undefined) Object.defineProperty(file, 'size', { value: size })
  // jsdom no sabe leerlos por partes.
  file.stream = () =>
    new ReadableStream({
      start: async (reader) => {
        reader.enqueue(new Uint8Array(await file.arrayBuffer()))
        reader.close()
      },
    })
  return file
}

/** Una página de una lista. Sin `total`, no hay más que lo que lleva. */
export function aPage(items: readonly unknown[], total = items.length): Response {
  return ok({ items, total, limit: 50, offset: 0 })
}
