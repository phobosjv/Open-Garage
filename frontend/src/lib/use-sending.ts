import { useState } from 'react'

import { toApiError, type ApiError } from './api'

interface Progress {
  about: unknown
  isSending: boolean
  error: ApiError | null
}

/**
 * Para lo que se hace al pulsar un botón: si está en marcha y qué ha fallado. Si `about` cambia, lo
 * que se estaba haciendo ya no cuenta: era para otra cosa.
 */
export function useSending(about: unknown = null) {
  const [last, setLast] = useState<Progress>({ about, isSending: false, error: null })
  const isCurrent = last.about === about
  const isSending = isCurrent && last.isSending
  const error = isCurrent ? last.error : null

  const send = async (action: () => Promise<void>) => {
    if (isSending) return
    const finish = (failure: ApiError | null) =>
      setLast((now) => (now.about === about ? { about, isSending: false, error: failure } : now))
    setLast({ about, isSending: true, error: null })
    try {
      await action()
      finish(null)
    } catch (cause) {
      const failure = toApiError(cause)
      // De una sesión terminada ya avisa la ventana para volver a entrar.
      finish(failure.code === 'unauthenticated' ? null : failure)
    }
  }
  return { isSending, error, send }
}
