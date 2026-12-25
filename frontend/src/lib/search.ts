import { request } from './api'
import type {
  CustomerResponse,
  DocumentKind,
  DocumentSearchRequest,
  DocumentSearchResponse,
  FoundDocumentResponse,
  MatchResponse,
} from './api-types'
import { documentPath } from './documents'
import type { Page } from './use-pages'
import type { Vehicle } from './vehicles'

export type Customer = CustomerResponse

/** «600 000 000»: la API lo da todo junto. Los de fuera de España se dejan como están. */
export function phoneText(phone: string): string {
  return phone.replace(/^(\+34)?(\d{3})(\d{3})(\d{3})$/, '$1 $2 $3 $4').trim()
}

/** Con el identificador también fuera, que es donde lo espera `usePages`. */
export interface FoundDocument extends FoundDocumentResponse {
  id: string
}

export interface DocumentPage extends Page<FoundDocument> {
  /** Cuántos saldrían buscando también dentro, si por sus datos no sale ninguno (SEA-R004). */
  inside_total: number | null
}

/** Un sitio de un documento en el que están las palabras. Se distingue por el lugar que ocupa. */
export interface FoundPlace extends MatchResponse {
  id: string
}

/** Las palabras encontradas, como están escritas en el documento. */
export function wordsIn(matches: readonly MatchResponse[]): string[] {
  const fragments = matches.flatMap((match) => match.fragments)
  return [...new Set(fragments.filter(({ is_match }) => is_match).map(({ text }) => text))]
}

/** Lo que se busca, y para qué. No sale nunca de la memoria (WEB-R002). */
export interface Criteria {
  text: string
  inText: boolean
  vehicle: Pick<Vehicle, 'id' | 'alias'> | null
  kind: DocumentKind | null
  categoryId: string | null
}

export const NOTHING: Criteria = {
  text: '',
  inText: false,
  vehicle: null,
  kind: null,
  categoryId: null,
}

export function hasFilter({ kind, categoryId }: Criteria): boolean {
  return kind !== null || categoryId !== null
}

/** Sin palabras, solo hay algo que pedir si se ha elegido un coche o un filtro. */
export function asksForDocuments(criteria: Criteria): boolean {
  return criteria.text !== '' || criteria.vehicle !== null || hasFilter(criteria)
}

/** Los coches y los clientes se buscan con palabras, y no si ya se ha elegido un coche. */
export function asksForWorkshop({ text, vehicle }: Criteria): boolean {
  return text !== '' && vehicle === null
}

export interface Slice {
  limit: number
  offset: number
}

export const searchApi = {
  async documents(criteria: Criteria, slice: Slice, signal?: AbortSignal): Promise<DocumentPage> {
    const { items, total, inside_total } = await request<DocumentSearchResponse>(
      'POST',
      '/document-searches',
      { query: { ...slice }, body: toBody(criteria), signal },
    )
    return { items: items.map((one) => ({ ...one, id: one.document.id })), total, inside_total }
  },
  /** Dentro de un solo documento y en las anotaciones del taller, por orden de página. */
  async inside(documentId: string, text: string, slice: Slice, signal?: AbortSignal) {
    const path = `${documentPath(documentId)}/searches`
    const options = { query: { ...slice }, body: { text }, signal }
    const { items, total } = await request<Page<MatchResponse>>('POST', path, options)
    const places = items.map((one, index) => ({ ...one, id: String(slice.offset + index) }))
    return { items: places, total } satisfies Page<FoundPlace>
  },
  vehicles: (text: string, slice: Slice, signal?: AbortSignal) =>
    request<Page<Vehicle>>('POST', '/vehicle-searches', {
      query: { ...slice },
      body: { text },
      signal,
    }),
  customers: (text: string, slice: Slice, signal?: AbortSignal) =>
    request<Page<Customer>>('POST', '/customer-searches', {
      query: { ...slice },
      body: { text },
      signal,
    }),
}

function toBody({ text, inText, vehicle, kind, categoryId }: Criteria) {
  return {
    text: text === '' ? null : text,
    in_text: inText,
    vehicle_id: vehicle?.id ?? null,
    kind,
    category_id: categoryId,
  } satisfies Partial<DocumentSearchRequest>
}
