import { useState } from 'react'

import { Button, ButtonLink, IconButton } from '../components/Button'
import { Dialog } from '../components/Dialog'
import { ErrorNotice } from '../components/ErrorNotice'
import { toApiError, type ApiError } from '../lib/api'
import { useSession } from '../lib/session'

export function MainMenu() {
  const [isOpen, setOpen] = useState(false)
  return (
    <>
      <IconButton icon="menu" label="Menú" onClick={() => setOpen(true)} />
      {isOpen && <MenuDialog onClose={() => setOpen(false)} />}
    </>
  )
}

function MenuDialog({ onClose }: { onClose: () => void }) {
  const { state } = useSession()
  const username = 'session' in state ? state.session.account.username : ''
  return (
    <Dialog title={username} onClose={onClose}>
      <ButtonLink to="/cuenta/contrasena">Cambiar la contraseña</ButtonLink>
      <SignOutButton />
    </Dialog>
  )
}

export function SignOutButton() {
  const { actions } = useSession()
  const [error, setError] = useState<ApiError | null>(null)
  const signOut = () => {
    setError(null)
    actions.signOut().catch((cause: unknown) => setError(toApiError(cause)))
  }
  return (
    <>
      {error && <ErrorNotice error={error} />}
      <Button look="second" onClick={signOut}>
        Salir
      </Button>
    </>
  )
}
