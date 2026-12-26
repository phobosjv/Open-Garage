import type { ReactNode } from 'react'

import styles from './DoneNotice.module.css'

/** Algo que hay que saber de lo que se está viendo. */
export function Notice({ children }: { children: ReactNode }) {
  return <div className={styles.notice}>{children}</div>
}

/** Lo que se acaba de hacer. Recibe el teclado, porque lo que se ha pulsado puede no estar ya. */
export function DoneNotice({ children }: { children: ReactNode }) {
  return (
    <div ref={focusOnMount} className={styles.notice} role="status" tabIndex={-1}>
      {children}
    </div>
  )
}

const focusOnMount = (element: HTMLElement | null) => {
  // Safari no se lo da si acaba de cerrarse una ventana y aún no lo ha colocado: medirlo le obliga.
  element?.getBoundingClientRect()
  element?.focus()
}
