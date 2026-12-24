import { useCallback } from 'react'

import { useLoad } from './use-load'
import { useSending } from './use-sending'

export interface Page<T> {
  items: T[]
  total: number
}

type PageLoader<T> = (offset: number, signal?: AbortSignal) => Promise<Page<T>>

/** Una lista larga, por páginas (API-R004). `loadPage` se guarda con `useCallback`, como en useLoad. */
export function usePages<T extends { id: string }>(loadPage: PageLoader<T>) {
  const loadFirst = useCallback((signal: AbortSignal) => loadPage(0, signal), [loadPage])
  const { loaded, setData } = useLoad(loadFirst)
  const { isSending, error, send } = useSending()

  const loadMore = () =>
    send(async () => {
      if (loaded.status !== 'ready') return
      const { items } = loaded.data
      const next = await loadPage(items.length)
      // Si entre medias se ha añadido algo, la página siguiente empieza por lo que ya se veía.
      const known = new Set(items.map(({ id }) => id))
      const fresh = next.items.filter(({ id }) => !known.has(id))
      setData({ items: [...items, ...fresh], total: next.total })
    })

  return { loaded, more: { isLoading: isSending, error, load: loadMore } }
}
