import { useEffect, useRef } from 'react'

import type { DocumentResponse } from '../../lib/api-types'
import { documentsApi } from '../../lib/documents'
import { useSession } from '../../lib/session'

const OFTEN_MS = 5_000
const SELDOM_MS = 30_000
const OFTEN_DURING_MS = 60_000

/**
 * Mientras se prepara, pregunta cómo va: a menudo al principio, y después de vez en cuando. Solo si se
 * está viendo la página. Si una vez falla, ya lo dirá la siguiente.
 */
export function useWatchPreparation(
  { id, preparation }: DocumentResponse,
  onChange: (document: DocumentResponse) => void,
) {
  const latest = useRef(onChange)
  useEffect(() => {
    latest.current = onChange
  })
  const isOpen = useSession().state.status === 'open'
  const isWaiting = isOpen && preparation.state === 'pending'

  useEffect(() => {
    if (!isWaiting) return
    return repeatWhileSeen(async (signal) => latest.current(await documentsApi.get(id, signal)))
  }, [id, isWaiting])
}

/** Devuelve cómo pararlo. */
function repeatWhileSeen(ask: (signal: AbortSignal) => Promise<void>): () => void {
  const stop = new AbortController()
  const { signal } = stop
  const startedAt = Date.now()
  let timer: ReturnType<typeof setTimeout> | undefined
  const isSeen = () => document.visibilityState === 'visible'
  const askNow = () => void ask(signal).then(wait, wait)
  const wait = () => {
    clearTimeout(timer)
    if (signal.aborted || !isSeen()) return
    const isRecent = Date.now() - startedAt < OFTEN_DURING_MS
    timer = setTimeout(askNow, isRecent ? OFTEN_MS : SELDOM_MS)
  }
  // Al volver a la página no se espera: puede haber terminado hace rato.
  document.addEventListener('visibilitychange', () => (isSeen() ? askNow() : wait()), { signal })
  wait()
  return () => {
    clearTimeout(timer)
    stop.abort()
  }
}
