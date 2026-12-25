import { useEffect, useState } from 'react'

import { toApiError, type ApiError } from './api'
import { useSession } from './session'

export type Load<T> =
  | { status: 'loading' }
  | { status: 'failed'; error: ApiError; retry: () => void }
  | { status: 'ready'; data: T }

type Outcome<T> = { status: 'failed'; error: ApiError } | { status: 'ready'; data: T }
type Loader<T> = (signal: AbortSignal) => Promise<T>

/** Lo que ya ha llegado, para no pedirlo otra vez al volver a la pantalla. Lo guarda quien la abre. */
export interface Memory<T> {
  data?: T
}

/**
 * Pide unos datos al abrir la pantalla. `loader` tiene que ser siempre la misma función mientras se
 * quiera lo mismo (`useCallback`): si cambia, se piden otra vez.
 *
 * Si la sesión termina, espera a que se vuelva a entrar. Lo que ya había llegado no se pide de nuevo:
 * puede haber un formulario a medias encima (WEB-R006).
 *
 * Con `memory`, empieza por lo que haya en ella y apunta lo que llega. Cada `loader` tiene la suya.
 */
export function useLoad<T>(loader: Loader<T>, memory?: Memory<T>) {
  const isOpen = useSession().state.status === 'open'
  const [attempt, setAttempt] = useState(0)
  const [last, setLast] = useState<{ loader: Loader<T>; outcome: Outcome<T> } | null>(() =>
    memory?.data === undefined ? null : { loader, outcome: { status: 'ready', data: memory.data } },
  )
  const outcome = last?.loader === loader ? last.outcome : null
  const isReady = outcome?.status === 'ready'

  useEffect(() => {
    if (!isOpen || isReady) return
    const cancel = new AbortController()
    const settle = (value: Outcome<T>) => {
      if (!cancel.signal.aborted) setLast({ loader, outcome: value })
    }
    loader(cancel.signal).then(
      (data) => settle({ status: 'ready', data }),
      (cause: unknown) => settle({ status: 'failed', error: toApiError(cause) }),
    )
    return () => cancel.abort()
  }, [loader, attempt, isOpen, isReady])

  useEffect(() => {
    if (memory && outcome?.status === 'ready') memory.data = outcome.data
  }, [memory, outcome])

  const retry = () => {
    setLast(null)
    setAttempt(attempt + 1)
  }
  /** A partir de lo que haya en ese momento: puede haber varios cambios a la vez. */
  const change = (update: (now: T) => T) =>
    setLast((now) => {
      if (now?.loader !== loader || now.outcome.status !== 'ready') return now
      return { loader, outcome: { status: 'ready', data: update(now.outcome.data) } }
    })
  /** Lo que ha contestado el servidor después de un cambio, para no pedirlo todo otra vez. */
  const setData = (data: T) => change(() => data)
  return { loaded: toLoad(outcome, retry), setData, change }
}

function toLoad<T>(outcome: Outcome<T> | null, retry: () => void): Load<T> {
  if (outcome === null) return { status: 'loading' }
  return outcome.status === 'failed' ? { ...outcome, retry } : outcome
}
