import { useState } from 'react'

import { Button } from '../../components/Button'
import { ConfirmDialog } from '../../components/ConfirmDialog'
import { DoneNotice } from '../../components/DoneNotice'
import { ErrorNotice } from '../../components/ErrorNotice'
import { ResetPassword } from '../../components/ResetPassword'
import { accountsApi, type Account } from '../../lib/accounts'
import { useSending } from '../../lib/use-sending'
import styles from './accounts.module.css'

interface AccountActionsProps {
  account: Account
  onChange: (changes: Partial<Account>) => void
}

/** Lo que puede hacer quien lleva el taller con la cuenta de otra persona. */
export function AccountActions({ account, onChange }: AccountActionsProps) {
  const { id, username, is_active } = account
  const [isDone, setDone] = useState(false)
  const setActive = async (active: boolean) => {
    onChange(await accountsApi.change(id, { is_active: active }))
    setDone(true)
  }
  const noteReset = () => {
    onChange({ must_change_password: true })
    setDone(false)
  }
  return (
    <>
      {isDone && (
        <DoneNotice key={String(is_active)}>
          <p>{is_active ? REACTIVATED : DEACTIVATED}</p>
        </DoneNotice>
      )}
      {is_active ? (
        <div className={styles.actions}>
          <ResetPassword account={account} onReset={noteReset} />
          <DeactivateButton username={username} onDeactivate={() => setActive(false)} />
        </div>
      ) : (
        <ReactivateButton onReactivate={() => setActive(true)} />
      )}
    </>
  )
}

const DEACTIVATED = 'Cuenta desactivada. Ya no puede entrar.'
const REACTIVATED = 'Cuenta reactivada. Entra con la contraseña que tenía.'

interface DeactivateButtonProps {
  username: string
  onDeactivate: () => Promise<void>
}

function DeactivateButton({ username, onDeactivate }: DeactivateButtonProps) {
  const [isAsking, setAsking] = useState(false)
  return (
    <>
      <Button look="danger" onClick={() => setAsking(true)}>
        Desactivar
      </Button>
      {isAsking && (
        <ConfirmDialog
          title={`¿Desactivar la cuenta de ${username}?`}
          keep="Dejarla activa"
          action="Desactivar"
          onConfirm={onDeactivate}
          onClose={() => setAsking(false)}
        >
          <p>No podrá entrar y, si está dentro, saldrá ahora mismo.</p>
          <p>Lo que ha hecho se queda en el taller. Puedes reactivarla cuando quieras.</p>
        </ConfirmDialog>
      )}
    </>
  )
}

/** Sin preguntar: no echa a nadie, y se deshace igual de fácil. */
function ReactivateButton({ onReactivate }: { onReactivate: () => Promise<void> }) {
  const { isSending, error, send } = useSending()
  return (
    <>
      {error && <ErrorNotice error={error} />}
      <div>
        <Button look="action" disabled={isSending} onClick={() => void send(onReactivate)}>
          Reactivar
        </Button>
      </div>
    </>
  )
}
