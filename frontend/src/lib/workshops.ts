import { request } from './api'
import type {
  AccountResponse,
  NewWorkshopRequest,
  NewWorkshopResponse,
  WorkshopChangeRequest,
  WorkshopResponse,
} from './api-types'
import type { Page } from './use-pages'

export type Workshop = WorkshopResponse

interface PageQuery {
  limit: number
  offset: number
}

/** Los talleres de la instalación. Solo contesta a quien la administra. */
export const workshopsApi = {
  list: (query: PageQuery, signal?: AbortSignal) =>
    request<Page<Workshop>>('GET', '/workshops', { query: { ...query }, signal }),
  get: (id: string, signal?: AbortSignal) => request<Workshop>('GET', workshopPath(id), { signal }),
  create: (body: NewWorkshopRequest) =>
    request<NewWorkshopResponse>('POST', '/workshops', { body }),
  change: (id: string, body: WorkshopChangeRequest) =>
    request<Workshop>('PATCH', workshopPath(id), { body }),
  owners: (id: string, query: PageQuery, signal?: AbortSignal) =>
    request<Page<AccountResponse>>('GET', `${workshopPath(id)}/owners`, {
      query: { ...query },
      signal,
    }),
}

/** El identificador puede venir de la dirección de la página: no se usa sin codificar. */
function workshopPath(id: string): string {
  return `/workshops/${encodeURIComponent(id)}`
}
