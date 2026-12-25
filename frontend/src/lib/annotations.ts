import { request } from './api'
import type {
  AnnotationChangeRequest,
  AnnotationResponse,
  NewAnnotationRequest,
  Role,
} from './api-types'
import { documentPath } from './documents'
import type { Slice } from './search'
import type { Page } from './use-pages'

export type Annotation = AnnotationResponse

export const annotationsApi = {
  list: (documentId: string, slice: Slice, signal?: AbortSignal) =>
    request<Page<Annotation>>('GET', listPath(documentId), { query: { ...slice }, signal }),
  add: (documentId: string, body: NewAnnotationRequest) =>
    request<Annotation>('POST', listPath(documentId), { body }),
  change: (documentId: string, id: string, body: AnnotationChangeRequest) =>
    request<Annotation>('PATCH', `${listPath(documentId)}/${id}`, { body }),
  /** Para siempre: no tienen papelera. */
  remove: (documentId: string, id: string) =>
    request<void>('DELETE', `${listPath(documentId)}/${id}`),
}

function listPath(documentId: string): string {
  return `${documentPath(documentId)}/annotations`
}

/** Las propias, y el responsable del taller, cualquiera (DOC-R015). */
export function canDelete({ is_own }: Annotation, role: Role): boolean {
  return is_own || role !== 'user'
}

/** La lista con esa anotación en su sitio, sea nueva o corregida. */
export function withAnnotation(page: Page<Annotation>, one: Annotation): Page<Annotation> {
  const { items, total } = page
  const others = items.filter(({ id }) => id !== one.id)
  const isNew = others.length === items.length
  const next = others.findIndex((other) => compare(one, other) < 0)
  const at = next < 0 ? others.length : next
  // Si va detrás de todo lo que ha llegado, y aún falta, saldrá en su sitio con «Ver más».
  const isShown = next >= 0 || items.length === total
  return {
    items: isShown ? [...others.slice(0, at), one, ...others.slice(at)] : others,
    total: isNew ? total + 1 : total,
  }
}

export function withoutAnnotation(page: Page<Annotation>, id: string): Page<Annotation> {
  const items = page.items.filter((one) => one.id !== id)
  return { items, total: page.total - (page.items.length - items.length) }
}

/** Como las ordena la API: primero sin página, después por página, y en cada una, por fecha. */
function compare(one: Annotation, other: Annotation): number {
  const pages = (one.page ?? 0) - (other.page ?? 0)
  return pages || Date.parse(one.created_at) - Date.parse(other.created_at)
}
