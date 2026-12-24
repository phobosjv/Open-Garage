import { vi } from 'vitest'

import type { ErrorCode } from '../lib/api'
import type { ModelResponse, SessionResponse, VehicleResponse } from '../lib/api-types'

/** Lo que ha pedido la web. */
export interface SentRequest {
  route: string // «POST /sessions»
  /** Una foto, tal cual. Lo demás, ya leído del JSON. */
  body: unknown
}

export const HOME_VEHICLES = 'GET /vehicles?limit=11'

type Reply = Response | (() => Response | Promise<Response>)

/** Hace de servidor. Lo que no se le ha enseñado a contestar es un fallo de la prueba. */
export function fakeApi(replies: Record<string, Reply>) {
  const sent: SentRequest[] = []
  // El inicio sale en casi todas las pruebas: si no se dice otra cosa, el taller no tiene coches.
  const answers = new Map<string, Reply>([[HOME_VEHICLES, aPage([])], ...Object.entries(replies)])

  const fetch = vi.fn(async (url: string, init: RequestInit) => {
    const route = `${init.method} ${url.replace('/api/v1', '')}`
    sent.push({ route, body: readBody(init.body) })
    const reply = answers.get(route)
    if (!reply) throw new Error(`Petición inesperada: ${route}`)
    return reply instanceof Response ? reply.clone() : reply()
  })
  vi.stubGlobal('fetch', fetch)

  return {
    sent,
    /** Cambia lo que contesta desde ahora. */
    reply: (route: string, reply: Reply) => answers.set(route, reply),
  }
}

function readBody(body: RequestInit['body']): unknown {
  if (!body || body instanceof Blob) return body ?? undefined
  return JSON.parse(String(body))
}

export function ok(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status })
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

/** Una página de una lista. Sin `total`, no hay más que lo que lleva. */
export function aPage(items: readonly unknown[], total = items.length): Response {
  return ok({ items, total, limit: 50, offset: 0 })
}
