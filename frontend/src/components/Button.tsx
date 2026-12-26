import type { ButtonHTMLAttributes, ReactNode } from 'react'
import { Link } from 'react-router-dom'

import styles from './Button.module.css'
import { Icon, type IconName } from './Icon'

type NativeProps = Omit<ButtonHTMLAttributes<HTMLButtonElement>, 'className'>

/**
 * Cada control, según lo que hace:
 * - `main`, la acción principal de la pantalla: uno por pantalla.
 * - `second`, otra acción, o el paso siguiente al terminar o al fallar algo.
 * - `shortcut`, un atajo a otra lista, junto a un título o bajo el buscador.
 * - `action`, algo que se hace con una ficha, dentro de ella o de un aviso.
 * - `danger`, lo que borra o quita algo: siempre al final.
 * Nada va subrayado: eso queda para un enlace dentro de una frase.
 */
type Look = 'main' | 'second' | 'shortcut' | 'action' | 'danger'

interface ButtonProps extends NativeProps {
  look?: Look
}

/** El texto dice lo que hace. Un dibujo, si ayuda, va dentro, delante del texto. */
export function Button({ look = 'main', type = 'button', ...rest }: ButtonProps) {
  return <button type={type} className={styles[look]} {...rest} />
}

interface ButtonLinkProps {
  to: string
  look: Look
  onClick?: () => void
  /** Lo que necesita saber la otra pantalla y no debe ir en la dirección (WEB-R002). */
  state?: unknown
  children: ReactNode
}

/** Igual que un botón, pero lleva a otra pantalla. */
export function ButtonLink({ look, ...rest }: ButtonLinkProps) {
  return <Link className={styles[look]} {...rest} />
}

interface FileLinkProps {
  href: string
  look: Look
  /** Lo guarda en el dispositivo. Si no, se abre en otra pestaña. */
  isDownload?: boolean
  children: ReactNode
}

/** Igual que un botón, pero lleva a un fichero. Nunca deja la web, tampoco si el fichero falla. */
export function FileLink({ look, isDownload = false, ...rest }: FileLinkProps) {
  const way = isDownload ? { download: '' } : { target: '_blank', rel: 'noopener' }
  return <a className={styles[look]} {...way} {...rest} />
}

interface IconLinkProps {
  icon: IconName
  label: string
  to: string
}

/** Un `IconButton` que lleva a otra pantalla. */
export function IconLink({ icon, label, to }: IconLinkProps) {
  return (
    <Link to={to} className={styles.icon} aria-label={label}>
      <Icon name={icon} />
    </Link>
  )
}

interface IconButtonProps extends NativeProps {
  icon: IconName
  label: string
  /** Cuántas cosas hay detrás. Sin ninguna, no se dice nada. */
  count?: number
}

/** Un botón que solo muestra un dibujo. `label` es lo que anuncia un lector de pantalla. */
export function IconButton(props: IconButtonProps) {
  const { icon, label, count = 0, type = 'button', ...rest } = props
  const name = count > 0 ? `${label}: ${count}` : label
  return (
    <button type={type} className={styles.icon} aria-label={name} {...rest}>
      <Icon name={icon} />
      {count > 0 && <span className={styles.count}>{count > 99 ? '99+' : count}</span>}
    </button>
  )
}
