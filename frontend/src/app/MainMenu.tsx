import { useState } from 'react'

import { Button, ButtonLink, FileLink, IconButton } from '../components/Button'
import { Dialog } from '../components/Dialog'
import { ErrorNotice } from '../components/ErrorNotice'
import { useOwnAccount, useSession } from '../lib/session'
import { useSending } from '../lib/use-sending'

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
  const { username = '', role = 'user' } = useOwnAccount() ?? {}
  return (
    <Dialog title={username} onClose={onClose}>
      <ButtonLink to="/coches">Tus coches</ButtonLink>
      <ButtonLink to="/explorar">Explorar</ButtonLink>
      <ButtonLink to="/papelera">Papelera</ButtonLink>
      {role !== 'user' && <ButtonLink to="/cuentas">Cuentas de tu taller</ButtonLink>}
      {role === 'admin' && <ButtonLink to="/administracion">Administración</ButtonLink>}
      <FileLink look="link" href="/manual-de-uso.pdf">
        Manual de uso
      </FileLink>
      <ButtonLink to="/cuenta/contrasena">Cambiar la contraseña</ButtonLink>
      <SignOutButton />
    </Dialog>
  )
}

export function SignOutButton() {
  const { actions } = useSession()
  const { isSending, error, send } = useSending()
  return (
    <>
      {error && <ErrorNotice error={error} />}
      <Button look="second" disabled={isSending} onClick={() => void send(actions.signOut)}>
        Salir
      </Button>
    </>
  )
}
