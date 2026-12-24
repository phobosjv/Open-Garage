import { useId, useLayoutEffect, useRef, type ReactNode } from 'react'

import { IconButton } from './Button'
import styles from './Dialog.module.css'

interface DialogProps {
  title: string
  /** Sin ella no se puede cerrar: hay que contestar. */
  onClose?: () => void
  children: ReactNode
}

/**
 * Una ventana sobre la pantalla. Está abierta mientras se dibuje. El navegador deja el teclado dentro
 * y, al cerrarla, lo devuelve a donde estaba.
 */
export function Dialog({ title, onClose, children }: DialogProps) {
  const dialog = useRef<HTMLDialogElement>(null)
  const titleId = useId()

  useLayoutEffect(() => {
    const element = dialog.current
    element?.showModal()
    return () => element?.close()
  }, [])

  return (
    <dialog
      ref={dialog}
      className={styles.dialog}
      aria-labelledby={titleId}
      onCancel={(event) => {
        event.preventDefault()
        onClose?.()
      }}
      onClick={(event) => {
        // Lo de dentro lo tapa todo: solo llega aquí lo que se pulsa fuera.
        if (event.target === dialog.current) onClose?.()
      }}
    >
      <div className={styles.content}>
        <div className={styles.header}>
          <h2 id={titleId}>{title}</h2>
          {onClose && <IconButton icon="close" label="Cerrar" onClick={onClose} />}
        </div>
        {children}
      </div>
    </dialog>
  )
}
