import { useEffect } from 'react'
import { Navigate, useLocation } from 'react-router-dom'

import { KeyTag } from '../../components/KeyTag'
import { APP_NAME, tabTitleOf } from '../../lib/app-name'
import { AS_FIRST_PAGE } from '../../lib/navigation'
import { useSession } from '../../lib/session'
import { SignInForm } from './SignInForm'
import styles from './SignInPage.module.css'

export function SignInPage() {
  const { state } = useSession()
  const from = usePageBefore()

  useEffect(() => {
    document.title = tabTitleOf('Entrar')
  }, [])

  if (state.status === 'open') return <Navigate to={from} replace state={AS_FIRST_PAGE} />
  if (state.status === 'temporary_password') {
    return <Navigate to="/cuenta/contrasena" replace state={{ from }} />
  }
  return (
    <main className={styles.page}>
      <h1>
        <KeyTag size="big">{APP_NAME}</KeyTag>
      </h1>
      <SignInForm />
      <p className={styles.help}>
        ¿Has olvidado la contraseña? Pide una nueva a la persona responsable de tu taller.
      </p>
    </main>
  )
}

/** La página que se quería abrir. La pone la propia web, así que siempre es una de las suyas. */
export function usePageBefore(): string {
  const { state } = useLocation() as { state: { from?: string } | null }
  return state?.from ?? '/'
}
