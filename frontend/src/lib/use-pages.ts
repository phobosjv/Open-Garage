import { useCallback } from 'react'

import { useLoad, type Memory } from './use-load'
import { useSending } from './use-sending'

export interface Page<T> {
  items: T[]
  total: number
}

type PageLoader<P> = (offset: number, signal?: AbortSignal) => Promise<P>

/** Una lista larga, por páginas (API-R004). `loadPage` y `memory` son como en useLoad. */
export function usePages<P extends Page<{ id: string }>>(
  loadPage: PageLoader<P>,
  memory?: Memory<P>,
) {
  const loadFirst = useCallback((signal: AbortSignal) => loadPage(0, signal), [loadPage])
  const { loaded, setData } = useLoad(loadFirst, memory)
  const { isSending, error, send } = useSending(loadPage)

  const loadMore = () =>
    send(async () => {
      if (loaded.status !== 'ready') return
      const { items } = loaded.data
      const next = await loadPage(items.length)
      // Si entre medias se ha añadido algo, la página siguiente empieza por lo que ya se veía.
      const known = new Set(items.map(({ id }) => id))
      const fresh = next.items.filter(({ id }) => !known.has(id))
      setData({ ...next, items: [...items, ...fresh] })
    })

  return { loaded, setData, more: { isLoading: isSending, error, load: loadMore } }
}
