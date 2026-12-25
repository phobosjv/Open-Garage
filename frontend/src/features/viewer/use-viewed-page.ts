import { useEffect } from 'react'
import { useLocation } from 'react-router-dom'

import type { ViewerLocationState } from '../../lib/documents'
import { useNoteInHistory } from '../../lib/navigation'

/** Safari no deja tocar el historial más de cien veces en medio minuto: se espera a que pare. */
const SETTLED_MS = 500

export function useViewerState(): ViewerLocationState {
  const { state } = useLocation() as { state: ViewerLocationState | null }
  return state ?? {}
}

/** Apunta por qué página se va, para seguir por ella al recargar. No va en la dirección (WEB-R002). */
export function useViewedPage(page: number) {
  const noted = useViewerState().page ?? 1
  const note = useNoteInHistory()
  useEffect(() => {
    if (page === noted) return
    const timer = setTimeout(() => note({ page }), SETTLED_MS)
    return () => clearTimeout(timer)
  }, [page, noted, note])
}
