import { useEffect, useRef } from 'react'

import { Button } from '../../components/Button'
import { sizeText } from '../../lib/documents'
import styles from './documents.module.css'

interface SendingStatusProps {
  /** Cuánto se ha enviado, de 0 a 1. `null` si no se está enviando. */
  sent: number | null
  file: File
  /** Termina un poco después de `sent`. Hasta entonces, el botón está desactivado. */
  isSending: boolean
  onCancel: () => void
}

/** El botón de subir y, mientras se envía, cuánto lleva. */
export function SendingStatus({ sent, file, isSending, onCancel }: SendingStatusProps) {
  const box = useFocusOnChange(isSending)
  return (
    <div ref={box} tabIndex={-1} className={styles.sending}>
      {sent === null ? (
        <Button type="submit" disabled={isSending}>
          Subir documento
        </Button>
      ) : (
        <Progress sent={sent} size={file.size} onCancel={onCancel} />
      )}
    </div>
  )
}

/** El botón pulsado desaparece al empezar y al cancelar: el teclado va a lo que ocupa su sitio. */
function useFocusOnChange(isSending: boolean) {
  const box = useRef<HTMLDivElement>(null)
  const last = useRef(isSending)
  useEffect(() => {
    if (last.current === isSending) return
    last.current = isSending
    const target = isSending ? box.current : box.current?.querySelector('button')
    target?.focus()
  }, [isSending])
  return box
}

interface ProgressProps {
  sent: number
  size: number
  onCancel: () => void
}

function Progress({ sent, size, onCancel }: ProgressProps) {
  // Una vez enviado, cancelar no serviría: el servidor lo puede haber guardado ya.
  if (sent === 1) {
    return (
      <>
        <p>Enviado. Comprobándolo y guardándolo…</p>
        <progress aria-label="Guardando" />
      </>
    )
  }
  return (
    <>
      <p>
        Subiendo: {Math.floor(sent * 100)} %, {sizeText(size * sent)} de {sizeText(size)}
      </p>
      <progress aria-label="Subiendo" value={sent} />
      <p className={styles.notes}>No cierres esta página hasta que termine.</p>
      <Button look="second" onClick={onCancel}>
        Cancelar
      </Button>
    </>
  )
}
