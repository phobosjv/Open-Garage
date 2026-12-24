import { useState } from 'react'

import { toApiError, type ApiError } from './api'

/** Para lo que se hace al pulsar un botón: si está en marcha y qué ha fallado. */
export function useSending() {
  const [isSending, setSending] = useState(false)
  const [error, setError] = useState<ApiError | null>(null)

  const send = async (action: () => Promise<void>) => {
    if (isSending) return
    setSending(true)
    setError(null)
    try {
      await action()
    } catch (cause) {
      const failure = toApiError(cause)
      // De una sesión terminada ya avisa la ventana para volver a entrar.
      if (failure.code !== 'unauthenticated') setError(failure)
    } finally {
      setSending(false)
    }
  }
  return { isSending, error, send }
}
