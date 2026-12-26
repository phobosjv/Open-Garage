import { request } from './api'
import type { AccountResponse, TemporaryPasswordResponse } from './api-types'

export type Account = AccountResponse

export const accountsApi = {
  resetPassword: (id: string) =>
    request<TemporaryPasswordResponse>(
      'POST',
      `/accounts/${encodeURIComponent(id)}/password-resets`,
    ),
}
