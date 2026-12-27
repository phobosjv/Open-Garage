import { useState, type SyntheticEvent } from 'react'

import { Button } from '../../components/Button'
import { Dialog } from '../../components/Dialog'
import { PasswordField, TextField } from '../../components/Field'
import { Form } from '../../components/Form'
import { backupsApi, type Backup, type BackupRequest } from '../../lib/backups'

interface RestoreDialogProps {
  backup: Backup
  onRestore: (request: BackupRequest) => void
  onClose: () => void
}

/**
 * Pide la contraseña y que se escriba la fecha de la copia (OPS-R008). Escribirla obliga a mirar cuál
 * se ha elegido: por eso no se puede pegar.
 */
export function RestoreDialog({ backup, onRestore, onClose }: RestoreDialogProps) {
  const [confirmation, setConfirmation] = useState('')
  const [password, setPassword] = useState('')
  const restore = async () => {
    onRestore(await backupsApi.restore(backup.id, { password, confirmation }))
    onClose()
  }
  return (
    <Dialog title="Restaurar una copia" onClose={onClose} isSticky>
      <Warning label={backup.label} />
      <Form fields={['confirmation', 'password']} onSubmit={restore}>
        {(isSending) => (
          <>
            <ConfirmationField
              label={backup.label}
              value={confirmation}
              onChange={setConfirmation}
            />
            <PasswordField
              label="Tu contraseña"
              name="password"
              value={password}
              onChange={setPassword}
              autoComplete="current-password"
              required
            />
            <Button onClick={onClose}>Dejar los datos como están</Button>
            <Button type="submit" look="second" disabled={isSending}>
              {isSending ? 'Pidiéndolo…' : 'Restaurar'}
            </Button>
          </>
        )}
      </Form>
    </Dialog>
  )
}

function Warning({ label }: { label: string }) {
  return (
    <>
      <p>
        Los datos de <strong>todos los talleres</strong> pasan a ser los de la copia del {label}. Lo
        que se haya guardado después se pierde.
      </p>
      <p>
        Antes se hace una copia de lo que hay ahora, por si hay que volver. Mientras dura, nadie
        puede usar la aplicación. Al terminar, todos tienen que entrar otra vez, también tú.
      </p>
    </>
  )
}

interface ConfirmationFieldProps {
  /** La fecha que hay que escribir. */
  label: string
  value: string
  onChange: (value: string) => void
}

function ConfirmationField({ label, value, onChange }: ConfirmationFieldProps) {
  return (
    <TextField
      label="Fecha y hora de la copia"
      name="confirmation"
      hint={`Escríbela tal como se ve: ${label}. No se puede pegar.`}
      value={value}
      onChange={onChange}
      onPaste={refuse}
      onDrop={refuse}
      autoComplete="off"
      autoCapitalize="none"
      autoCorrect="off"
      spellCheck={false}
      data-first
      required
    />
  )
}

const refuse = (event: SyntheticEvent) => event.preventDefault()
