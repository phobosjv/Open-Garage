import { useId, useLayoutEffect, useRef, type ReactNode } from 'react'

import { IconButton } from './Button'
import styles from './Dialog.module.css'

interface DialogProps {
  title: string
  /** Sin ella no se puede cerrar: hay que contestar. */
  onClose?: () => void
  /** Si dentro hay algo escrito, pulsar fuera sin querer no lo tira. */
  isSticky?: boolean
  children: ReactNode
}

/**
 * Una ventana sobre la pantalla. Está abierta mientras se dibuje. El navegador deja el teclado dentro
 * y, al cerrarla, lo devuelve a donde estaba. Empieza en lo que lleve `data-first`, si hay algo.
 */
export function Dialog({ title, onClose, isSticky = false, children }: DialogProps) {
  const dialog = useRef<HTMLDialogElement>(null)
  const titleId = useId()

  useLayoutEffect(() => {
    const element = dialog.current
    element?.showModal()
    element?.querySelector<HTMLElement>('[data-first]')?.focus()
    return () => element?.close()
  }, [])

  return (
    <dialog
      ref={dialog}
      className={styles.dialog}
      aria-labelledby={titleId}
      onCancel={(event) => {
        // Con una ventana encima de otra, la tecla Escape solo cierra la de arriba.
        if (event.target !== dialog.current) return
        event.preventDefault()
        onClose?.()
      }}
      onClick={(event) => {
        // Lo de dentro lo tapa todo: solo llega aquí lo que se pulsa fuera.
        if (event.target === dialog.current && !isSticky) onClose?.()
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
