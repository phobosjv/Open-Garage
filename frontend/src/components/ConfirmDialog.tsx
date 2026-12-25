import type { ReactNode } from 'react'

import { useSending } from '../lib/use-sending'
import { Button } from './Button'
import { Dialog } from './Dialog'
import { ErrorNotice } from './ErrorNotice'

interface ConfirmDialogProps {
  title: string
  /** Lo que lo deja todo como está. Es el botón principal: el otro no se puede deshacer. */
  keep: string
  action: string
  onConfirm: () => Promise<void>
  onClose: () => void
  /** Qué se pierde. */
  children: ReactNode
}

/** Pregunta antes de algo que no se puede deshacer (WEB-R009). Quien la abre la cierra al terminar. */
export function ConfirmDialog(props: ConfirmDialogProps) {
  const { title, keep, action, onConfirm, onClose, children } = props
  const { isSending, error, send } = useSending()
  return (
    <Dialog title={title} onClose={onClose}>
      {children}
      {error && <ErrorNotice error={error} />}
      <Button onClick={onClose}>{keep}</Button>
      <Button look="second" disabled={isSending} onClick={() => void send(onConfirm)}>
        {action}
      </Button>
    </Dialog>
  )
}
