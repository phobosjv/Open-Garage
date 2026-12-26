import { request } from './api'
import type {
  AccountChangeRequest,
  AccountResponse,
  NewAccountRequest,
  NewAccountResponse,
  TemporaryPasswordResponse,
} from './api-types'
import type { Page } from './use-pages'

export type Account = AccountResponse

interface PageQuery {
  limit: number
  offset: number
}

/** Las cuentas del taller propio. Al `admin` también le deja restablecer la de otro responsable. */
export const accountsApi = {
  list: (query: PageQuery, signal?: AbortSignal) =>
    request<Page<Account>>('GET', '/accounts', { query: { ...query }, signal }),
  create: (body: NewAccountRequest) => request<NewAccountResponse>('POST', '/accounts', { body }),
  change: (id: string, body: AccountChangeRequest) =>
    request<Account>('PATCH', `/accounts/${encodeURIComponent(id)}`, { body }),
  resetPassword: (id: string) =>
    request<TemporaryPasswordResponse>(
      'POST',
      `/accounts/${encodeURIComponent(id)}/password-resets`,
    ),
}
