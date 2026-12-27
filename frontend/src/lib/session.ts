import { createContext, useContext } from 'react'

import { request, type ApiError } from './api'
import type { Role, SessionResponse } from './api-types'

export type Session = SessionResponse

export type SessionState =
  | { status: 'loading' }
  | { status: 'unreachable'; error: ApiError } // al abrir la web, el servidor no contesta
  | { status: 'closed' }
  | { status: 'temporary_password'; session: Session }
  | { status: 'open'; session: Session }
  | { status: 'expired'; session: Session } // se pide entrar sin perder la pantalla
  | { status: 'restoring' } // se está restaurando una copia: nadie puede usar la web

export interface SessionActions {
  /** Vuelve a preguntar quién es. */
  check: () => Promise<void>
  signIn: (username: string, password: string) => Promise<void>
  signOut: () => Promise<void>
  /** Sin `current`, usa la temporal con la que se acaba de entrar. */
  changePassword: (next: string, current?: string) => Promise<void>
  /** El taller propio se llama ahora así: se acaba de cambiar desde aquí. */
  noteWorkshopName: (name: string) => void
  /** Si se recuerda la contraseña temporal recién escrita, para no pedirla otra vez. */
  remembersPassword: () => boolean
}

export const sessionApi = {
  current: () => request<Session>('GET', '/sessions/current'),
  open: (username: string, password: string) =>
    request<Session>('POST', '/sessions', { body: { username, password } }),
  close: () => request<void>('DELETE', '/sessions/current'),
  changePassword: (current_password: string, new_password: string) =>
    request<void>('PUT', '/accounts/me/password', { body: { current_password, new_password } }),
}

export interface SessionContextValue {
  state: SessionState
  actions: SessionActions
}

export const SessionContext = createContext<SessionContextValue | null>(null)

export function useSession(): SessionContextValue {
  const value = useContext(SessionContext)
  if (!value) throw new Error('useSession se usa dentro de SessionProvider')
  return value
}

/** El taller de quien mira. Sin sesión, `null`. */
export function useOwnWorkshopId(): string | null {
  const { state } = useSession()
  return 'session' in state ? state.session.workshop.id : null
}

/** La cuenta de quien mira. Sin sesión, `null`. */
export function useOwnAccount(): Session['account'] | null {
  const { state } = useSession()
  return 'session' in state ? state.session.account : null
}

/** Su rol, para no ofrecerle lo que se le va a rechazar (WEB-R001). Sin sesión, `null`. */
export function useRole(): Role | null {
  return useOwnAccount()?.role ?? null
}

/** Si lleva su taller: puede hacer en él lo que no tiene vuelta atrás. */
export function useIsManager(): boolean {
  const role = useRole()
  return role === 'owner' || role === 'admin'
}
