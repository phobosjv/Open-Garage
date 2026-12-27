import { useEffect, useMemo, useState, useSyncExternalStore, type ReactNode } from 'react'

import { isRestoring, onSessionProblem, toApiError, type SessionProblem } from '../lib/api'
import {
  sessionApi,
  SessionContext,
  type Session,
  type SessionActions,
  type SessionState,
} from '../lib/session'

/** Cargar la página de nuevo vacía la memoria: no queda nada de la cuenta anterior (WEB-R007). */
export const reloadAt = {
  signIn: () => window.location.replace('/entrar'),
  start: () => window.location.replace('/'),
}

function stateFor(session: Session): SessionState {
  return { status: session.must_change_password ? 'temporary_password' : 'open', session }
}

class SessionStore implements SessionActions {
  private state: SessionState = { status: 'loading' }
  private typedPassword: string | null = null
  private readonly listeners = new Set<() => void>()

  readonly read = () => this.state

  readonly subscribe = (listener: () => void) => {
    this.listeners.add(listener)
    return () => this.listeners.delete(listener)
  }

  readonly check = async () => {
    this.change({ status: 'loading' })
    try {
      this.change(stateFor(await sessionApi.current()))
    } catch (cause) {
      const error = toApiError(cause)
      if (isRestoring(error)) return this.change({ status: 'restoring' })
      const isClosed = error.code === 'unauthenticated'
      this.change(isClosed ? { status: 'closed' } : { status: 'unreachable', error })
    }
  }

  readonly signIn = async (username: string, password: string) => {
    const session = await sessionApi.open(username, password)
    if (this.state.status === 'expired' && this.state.session.account.id !== session.account.id) {
      return reloadAt.start()
    }
    this.typedPassword = session.must_change_password ? password : null
    this.change(stateFor(session))
  }

  readonly signOut = async () => {
    try {
      await sessionApi.close()
    } catch (cause) {
      if (toApiError(cause).code !== 'unauthenticated') throw cause
    }
    // Oculta lo que hay ya, pero no enseña el formulario: lo escrito se perdería al recargar.
    this.change({ status: 'loading' })
    reloadAt.signIn()
  }

  readonly changePassword = async (next: string, current = this.typedPassword ?? '') => {
    await sessionApi.changePassword(current, next)
    this.typedPassword = null
    if ('session' in this.state) this.change({ status: 'open', session: this.state.session })
  }

  readonly noteWorkshopName = (name: string) => {
    if (!('session' in this.state)) return
    const { session } = this.state
    this.change({ ...this.state, session: { ...session, workshop: { ...session.workshop, name } } })
  }

  readonly remembersPassword = () => this.typedPassword !== null

  /**
   * Lo que cuenta la API en cualquier petición. Restaurar una copia lo para todo. Lo demás, si ya
   * no había sesión, no cambia nada.
   */
  readonly noteProblem = (problem: SessionProblem) => {
    if (problem === 'restoring') {
      if (this.state.status !== 'restoring') this.change({ status: 'restoring' })
      return
    }
    if (!('session' in this.state)) return
    const status = problem === 'unauthenticated' ? 'expired' : 'temporary_password'
    this.change({ status, session: this.state.session })
  }

  private change(state: SessionState) {
    this.state = state
    for (const listener of this.listeners) listener()
  }
}

export function SessionProvider({ children }: { children: ReactNode }) {
  const [store] = useState(() => new SessionStore())
  const state = useSyncExternalStore(store.subscribe, store.read, store.read)

  useEffect(() => {
    void store.check()
    // El navegador puede recuperar la página tal como estaba al pulsar «volver».
    const recheck = (event: PageTransitionEvent) => {
      if (event.persisted) void store.check()
    }
    window.addEventListener('pageshow', recheck)
    const stopListening = onSessionProblem(store.noteProblem)
    return () => {
      window.removeEventListener('pageshow', recheck)
      stopListening()
    }
  }, [store])

  const value = useMemo(() => ({ state, actions: store }), [state, store])
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>
}
