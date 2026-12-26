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
  const { loaded, setData, change } = useLoad(loadFirst, memory)
  const { isSending, error, send } = useSending(loadPage)

  const loadMore = () =>
    send(async () => {
      if (loaded.status !== 'ready') return
      const next = await loadPage(loaded.data.items.length)
      change(({ items }) => {
        // Si entre medias se ha añadido algo, la página siguiente empieza por lo que ya se veía.
        const known = new Set(items.map(({ id }) => id))
        const fresh = next.items.filter(({ id }) => !known.has(id))
        return { ...next, items: [...items, ...fresh] }
      })
    })

  /** Cambia uno de la lista, a partir de lo que haya en ese momento. */
  const update = (id: string, changes: Partial<P['items'][number]>) =>
    change((page) => {
      const items = page.items.map((one) => (one.id === id ? { ...one, ...changes } : one))
      return { ...page, items }
    })

  /** Quita de la lista uno que ya no está en ella. */
  const remove = (id: string) =>
    change((page) => {
      const items = page.items.filter((one) => one.id !== id)
      return { ...page, items, total: page.total - (page.items.length - items.length) }
    })

  return { loaded, setData, update, remove, more: { isLoading: isSending, error, load: loadMore } }
}
