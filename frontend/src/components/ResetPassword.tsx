import { useState } from 'react'

import { accountsApi, type Account } from '../lib/accounts'
import { invitationFor, type Invitation } from '../lib/invitations'
import { Button } from './Button'
import { ConfirmDialog } from './ConfirmDialog'
import { Dialog } from './Dialog'
import { InvitationCard } from './Invitation'

interface ResetPasswordProps {
  account: Account
  onReset: () => void
}

/** Para quien ha olvidado su contraseña: pregunta, y enseña una invitación nueva. */
export function ResetPassword({ account: { id, username }, onReset }: ResetPasswordProps) {
  const [isAsking, setAsking] = useState(false)
  const [invitation, setInvitation] = useState<Invitation | null>(null)
  const reset = async () => {
    setInvitation(invitationFor(username, await accountsApi.resetPassword(id)))
    setAsking(false)
    onReset()
  }
  return (
    <>
      <Button look="action" onClick={() => setAsking(true)}>
        Restablecer contraseña
      </Button>
      {isAsking && (
        <ConfirmDialog
          title={`¿Restablecer la contraseña de ${username}?`}
          keep="Dejarla como está"
          action="Restablecer"
          onConfirm={reset}
          onClose={() => setAsking(false)}
        >
          <p>
            La que tiene dejará de servir. Si está dentro, saldrá ahora mismo de todos sus
            dispositivos.
          </p>
        </ConfirmDialog>
      )}
      {invitation && (
        <Dialog title="Contraseña restablecida" onClose={() => setInvitation(null)} isSticky>
          <InvitationCard invitation={invitation} />
        </Dialog>
      )}
    </>
  )
}
