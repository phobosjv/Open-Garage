import { useState, type ReactNode } from 'react'
import { useNavigate } from 'react-router-dom'

import { Button, ButtonLink } from '../../components/Button'
import { PasswordField } from '../../components/Field'
import { Form } from '../../components/Form'
import { Page } from '../../components/Page'
import { AS_FIRST_PAGE } from '../../lib/navigation'
import { useSession } from '../../lib/session'
import { usePageBefore } from './SignInPage'

const TITLE = 'Cambiar la contraseña'
const CURRENT = 'current_password'
const NEXT = 'new_password'

export function ChangePasswordPage({ signOut }: { signOut: ReactNode }) {
  const { state } = useSession()
  const [isDone, setDone] = useState(false)
  const before = usePageBefore()
  const from = before === '/cuenta/contrasena' ? '/' : before
  const navigate = useNavigate()

  if (isDone) return <PasswordChanged />
  if (state.status === 'temporary_password') {
    return (
      <Page title="Elige tu contraseña">
        <p>La que te han dado es temporal. Antes de seguir, cámbiala por una tuya.</p>
        <PasswordForm onDone={() => navigate(from, { replace: true, state: AS_FIRST_PAGE })} />
        {signOut}
      </Page>
    )
  }
  return (
    <Page title={TITLE} parent="/">
      <PasswordForm onDone={() => setDone(true)} />
    </Page>
  )
}

function PasswordChanged() {
  return (
    <Page title={TITLE}>
      <p role="status">
        Contraseña cambiada. Se ha cerrado tu sesión en los demás dispositivos: allí tendrás que
        entrar con la nueva.
      </p>
      <ButtonLink to="/" look="main">
        Ir al inicio
      </ButtonLink>
    </Page>
  )
}

function PasswordForm({ onDone }: { onDone: () => void }) {
  const { actions } = useSession()
  // Solo al abrir la pantalla: al cambiarla se olvida, y el campo aparecería de repente.
  const [asksCurrent] = useState(() => !actions.remembersPassword())
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const change = async () => {
    await actions.changePassword(next, asksCurrent ? current : undefined)
    onDone()
  }

  return (
    <Form fields={asksCurrent ? [CURRENT, NEXT] : [NEXT]} onSubmit={change}>
      {(isSending) => (
        <>
          {asksCurrent && <CurrentPassword value={current} onChange={setCurrent} />}
          <NextPassword value={next} onChange={setNext} />
          <Button type="submit" disabled={isSending}>
            {isSending ? 'Cambiando…' : 'Cambiar la contraseña'}
          </Button>
        </>
      )}
    </Form>
  )
}

interface ValueProps {
  value: string
  onChange: (value: string) => void
}

function CurrentPassword(props: ValueProps) {
  return (
    <PasswordField
      {...props}
      label="Contraseña actual"
      name={CURRENT}
      autoComplete="current-password"
      required
    />
  )
}

function NextPassword(props: ValueProps) {
  return (
    <PasswordField
      {...props}
      label="Contraseña nueva"
      name={NEXT}
      autoComplete="new-password"
      hint="12 caracteres como mínimo. Una frase larga es fácil de recordar."
      minLength={12}
      required
    />
  )
}
