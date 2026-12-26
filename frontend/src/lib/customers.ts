import { request } from './api'
import type { CustomerChangeRequest, CustomerResponse, NewCustomerRequest } from './api-types'
import { textOf, textOrNull } from './form-values'
import type { Page } from './use-pages'

export type Customer = CustomerResponse

export const customersApi = {
  list: (limit: number, offset: number, signal?: AbortSignal) =>
    request<Page<Customer>>('GET', '/customers', { query: { limit, offset }, signal }),
  get: (id: string, signal?: AbortSignal) => request<Customer>('GET', customerPath(id), { signal }),
  create: (body: NewCustomerRequest) => request<Customer>('POST', '/customers', { body }),
  change: (id: string, body: CustomerChangeRequest) =>
    request<Customer>('PATCH', customerPath(id), { body }),
  remove: (id: string) => request<void>('DELETE', customerPath(id)),
}

/** El identificador puede venir de la dirección de la página: no se usa sin codificar. */
function customerPath(id: string): string {
  return `/customers/${encodeURIComponent(id)}`
}

/** «600 000 000»: la API lo da todo junto. Los de fuera de España se dejan como están. */
export function phoneText(phone: string): string {
  return phone.replace(/^(\+34)?(\d{3})(\d{3})(\d{3})$/, '$1 $2 $3 $4').trim()
}

/** Lo escrito en el formulario, tal cual, aunque todavía no valga. No lleva nada más (CUS-R001). */
export interface CustomerDraft {
  name: string
  phone: string
  notes: string
}

export const EMPTY_CUSTOMER: CustomerDraft = { name: '', phone: '', notes: '' }

export function customerDraftOf({ name, phone, notes }: Customer): CustomerDraft {
  return { name, phone: textOf(phone), notes: textOf(notes) }
}

export function newCustomerOf({ name, phone, notes }: CustomerDraft): NewCustomerRequest {
  return { name, phone: textOrNull(phone), notes: textOrNull(notes) }
}

/** Solo lo que ha cambiado: lo demás lo puede haber corregido otra persona mientras tanto. */
export function customerChanges(before: CustomerDraft, now: CustomerDraft): CustomerChangeRequest {
  const { name, phone, notes } = newCustomerOf(now)
  return {
    ...(now.name !== before.name && { name }),
    ...(now.phone !== before.phone && { phone }),
    ...(now.notes !== before.notes && { notes }),
  }
}
