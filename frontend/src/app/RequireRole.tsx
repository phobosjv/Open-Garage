import { Outlet } from 'react-router-dom'

import type { Role } from '../lib/api-types'
import { useRole } from '../lib/session'
import { NotFoundPage } from './NotFoundPage'

/** A quien no le toca, como si no existiera, sin preguntar nada. Quien decide es el servidor. */
export function RequireRole({ roles }: { roles: readonly Role[] }) {
  const role = useRole()
  return role !== null && roles.includes(role) ? <Outlet /> : <NotFoundPage />
}
