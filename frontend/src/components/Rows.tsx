import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'

import styles from './Rows.module.css'

/** Una lista de cosas con nombre, hecha con `Row`: documentos, talleres, cuentas... */
export function Rows({ children }: { children: ReactNode }) {
  return (
    <ul role="list" className={styles.list}>
      {children}
    </ul>
  )
}

interface RowProps {
  title: string
  /** Lo que hay que saber de ella de un vistazo. */
  note?: string
  /** A dónde lleva. Sin ella, no se puede pulsar. */
  to?: string
  /** Lo que va debajo. */
  children?: ReactNode
}

export function Row({ title, note, to, children }: RowProps) {
  const name = (
    <>
      <p className={styles.title}>{title}</p>
      {note && <p className={styles.note}>{note}</p>}
    </>
  )
  return (
    // Con «Ver más», el teclado va a la primera nueva.
    <li tabIndex={-1}>
      {to === undefined ? (
        <div>{name}</div>
      ) : (
        <Link to={to} className={styles.link}>
          {name}
        </Link>
      )}
      {children}
    </li>
  )
}
