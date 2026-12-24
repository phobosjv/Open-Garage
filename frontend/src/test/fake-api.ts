import { vi } from 'vitest'

import type { ErrorCode } from '../lib/api'
import type { SessionResponse } from '../lib/api-types'

/** Lo que ha pedido la web. */
export interface SentRequest {
  route: string // «POST /sessions»
  body: unknown
}

type Reply = Response | (() => Response | Promise<Response>)

/** Hace de servidor. Lo que no se le ha enseñado a contestar es un fallo de la prueba. */
export function fakeApi(replies: Record<string, Reply>) {
  const sent: SentRequest[] = []
  const answers = new Map(Object.entries(replies))

  const fetch = vi.fn(async (url: string, init: RequestInit) => {
    const route = `${init.method} ${url.replace('/api/v1', '')}`
    sent.push({ route, body: init.body ? JSON.parse(String(init.body)) : undefined })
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
