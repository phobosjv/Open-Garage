import { useState } from 'react'

import { Button, IconButton } from '../components/Button'
import { Dialog } from '../components/Dialog'
import { ErrorNotice } from '../components/ErrorNotice'
import { OptionFile, OptionLink, Options } from '../components/Options'
import { useIsManager, useOwnAccount, useSession } from '../lib/session'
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
  const { username = '', role } = useOwnAccount() ?? {}
  const isManager = useIsManager()
  const isAdmin = role === 'admin'
  return (
    <Dialog title={username} onClose={onClose}>
      <Options>
        <OptionLink to="/coches">Tus coches</OptionLink>
        <OptionLink to="/clientes">Tus clientes</OptionLink>
        <OptionLink to="/explorar">Explorar</OptionLink>
        <OptionLink to="/papelera">Papelera</OptionLink>
      </Options>
      {(isManager || isAdmin) && (
        <Options>
          {isManager && <OptionLink to="/cuentas">Cuentas de tu taller</OptionLink>}
          {isAdmin && <OptionLink to="/administracion">Administración</OptionLink>}
        </Options>
      )}
      <Options>
        <OptionFile href="/manual-de-uso.pdf">Manual de uso</OptionFile>
        <OptionLink to="/cuenta/contrasena">Cambiar la contraseña</OptionLink>
      </Options>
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
