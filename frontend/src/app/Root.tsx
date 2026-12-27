import { useState } from 'react'
import { Navigate, Outlet, useLocation } from 'react-router-dom'

import { Button } from '../components/Button'
import { Dialog } from '../components/Dialog'
import { SignInForm } from '../features/session/SignInForm'
import { SearchMemoryContext, type SearchMemory } from '../lib/search-memory'
import { useSession } from '../lib/session'
import { RestoringPage } from './RestoringPage'
import { reloadAt, SessionProvider } from './SessionProvider'
import { StartPage } from './StartPage'

const PASSWORD_PATH = '/cuenta/contrasena'

export function Root() {
  return (
    <SessionProvider>
      <CurrentScreen />
    </SessionProvider>
  )
}

function CurrentScreen() {
  const { state, actions } = useSession()
  if (state.status === 'restoring') return <RestoringPage />
  if (state.status === 'loading' || state.status === 'unreachable') {
    const error = state.status === 'unreachable' ? state.error : undefined
    return <StartPage error={error} onRetry={() => void actions.check()} />
  }
  return (
    <>
      <Outlet />
      {state.status === 'expired' && <SessionExpired username={state.session.account.username} />}
    </>
  )
}

/** Encima de lo que hubiera, que sigue ahí con todo lo escrito (WEB-R006). */
function SessionExpired({ username }: { username: string }) {
  return (
    <Dialog title="Tu sesión ha terminado">
      <p>Vuelve a entrar para seguir donde estabas.</p>
      <SignInForm knownUsername={username} />
      <Button look="second" onClick={reloadAt.signIn}>
        Salir
      </Button>
    </Dialog>
  )
}

/**
 * Todo menos `/entrar` cuelga de aquí. Lo que decide es el servidor: esto solo evita un error.
 *
 * También las búsquedas hechas: al cerrarse la sesión desaparecen con lo demás (WEB-R007).
 */
export function RequireSession() {
  const [searches] = useState<SearchMemory>(() => new Map())
  const { state } = useSession()
  const { pathname } = useLocation()
  if (state.status === 'closed') {
    return <Navigate to="/entrar" replace state={{ from: pathname }} />
  }
  if (state.status === 'temporary_password' && pathname !== PASSWORD_PATH) {
    return <Navigate to={PASSWORD_PATH} replace state={{ from: pathname }} />
  }
  return (
    <SearchMemoryContext.Provider value={searches}>
      <Outlet />
    </SearchMemoryContext.Provider>
  )
}
