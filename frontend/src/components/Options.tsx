import type { CSSProperties, ReactNode } from 'react'
import { Link } from 'react-router-dom'

import { Icon } from './Icon'
import styles from './Options.module.css'

/**
 * Las opciones de un menú, en filas enteras como las listas. Lo que quita algo va en otro `Options`,
 * al final, con `isDangerous`.
 */
export function Options({ children }: { children: ReactNode }) {
  return (
    <ul role="list" className={styles.options}>
      {children}
    </ul>
  )
}

/** Lleva a otra pantalla: termina en ›. */
export function OptionLink({ to, children }: { to: string; children: ReactNode }) {
  return (
    <li>
      <Link to={to} className={styles.option}>
        {children}
        <Icon name="forward" />
      </Link>
    </li>
  )
}

interface OptionFileProps {
  href: string
  /** Lo guarda en el dispositivo. Si no, se abre en otra pestaña. */
  isDownload?: boolean
  children: ReactNode
}

/** Lleva a un fichero. Nunca deja la web, tampoco si el fichero falla. */
export function OptionFile({ href, isDownload = false, children }: OptionFileProps) {
  const way = isDownload ? { download: '' } : { target: '_blank', rel: 'noopener' }
  return (
    <li>
      <a href={href} className={styles.option} {...way}>
        {children}
        <Icon name={isDownload ? 'download' : 'external'} />
      </a>
    </li>
  )
}

interface OptionButtonProps {
  onClick: () => void
  /** Quita algo: va en rojo. Si no se puede deshacer, lo pregunta antes quien la usa (WEB-R009). */
  isDangerous?: boolean
  disabled?: boolean
  /** Lo que cuelga de otra, en el índice de un PDF. */
  depth?: number
  children: ReactNode
}

export function OptionButton({ isDangerous = false, depth = 0, ...rest }: OptionButtonProps) {
  return (
    <li>
      <button
        type="button"
        className={isDangerous ? styles.dangerous : styles.option}
        style={indent(depth)}
        {...rest}
      />
    </li>
  )
}

/** Una fila que no se pulsa: un capítulo del índice que no lleva a ninguna página. */
export function OptionText({ depth = 0, children }: { depth?: number; children: ReactNode }) {
  return (
    <li className={styles.text} style={indent(depth)}>
      {children}
    </li>
  )
}

function indent(depth: number): CSSProperties | undefined {
  return depth > 0 ? { paddingLeft: `${1 + depth}rem` } : undefined
}
