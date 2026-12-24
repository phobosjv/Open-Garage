import { useCallback } from 'react'

import {
  asksForDocuments,
  asksForWorkshop,
  searchApi,
  type DocumentPage,
  type Slice,
} from '../../lib/search'
import type { SearchRun } from '../../lib/search-memory'
import { usePages } from '../../lib/use-pages'

/** De los coches y los clientes, primero tres: así los documentos no quedan lejos. */
const FIRST_FEW = 3
const WORKSHOP_PAGE = 24
const DOCUMENTS_PAGE = 20

const NO_ITEMS = { items: [], total: 0 }
const NO_DOCUMENTS: DocumentPage = { ...NO_ITEMS, inside_total: null }

/** Lo que ocupa la página que empieza ahí. */
const workshopSlice = (offset: number): Slice => ({
  limit: offset === 0 ? FIRST_FEW : WORKSHOP_PAGE,
  offset,
})

/**
 * Los tres grupos, cada uno con su petición. Con otra búsqueda se piden de nuevo, y lo que llegue de la
 * anterior ya no cuenta (AC-102). Lo que no hace falta pedir sale vacío.
 */
export function useResults({ criteria, ...memory }: SearchRun) {
  const vehicles = usePages(
    useCallback(
      async (offset: number, signal?: AbortSignal) =>
        asksForWorkshop(criteria)
          ? searchApi.vehicles(criteria.text, workshopSlice(offset), signal)
          : NO_ITEMS,
      [criteria],
    ),
    memory.vehicles,
  )
  const customers = usePages(
    useCallback(
      async (offset: number, signal?: AbortSignal) =>
        asksForWorkshop(criteria)
          ? searchApi.customers(criteria.text, workshopSlice(offset), signal)
          : NO_ITEMS,
      [criteria],
    ),
    memory.customers,
  )
  const documents = usePages(
    useCallback(
      async (offset: number, signal?: AbortSignal) =>
        asksForDocuments(criteria)
          ? searchApi.documents(criteria, { limit: DOCUMENTS_PAGE, offset }, signal)
          : NO_DOCUMENTS,
      [criteria],
    ),
    memory.documents,
  )
  return { vehicles, customers, documents }
}

export type Results = ReturnType<typeof useResults>
