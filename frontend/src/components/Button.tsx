import type { ButtonHTMLAttributes, ReactNode } from 'react'
import { Link } from 'react-router-dom'

import styles from './Button.module.css'
import { Icon, type IconName } from './Icon'

type NativeProps = Omit<ButtonHTMLAttributes<HTMLButtonElement>, 'className'>

interface ButtonProps extends NativeProps {
  look?: 'main' | 'second' | 'link'
}

/** El texto dice lo que hace. `main` es el de la acción principal: uno por pantalla. */
export function Button({ look = 'main', type = 'button', ...rest }: ButtonProps) {
  return <button type={type} className={styles[look]} {...rest} />
}

interface ButtonLinkProps {
  to: string
  look?: 'main' | 'second' | 'link'
  onClick?: () => void
  children: ReactNode
}

/** Igual que un botón, pero lleva a otra pantalla. */
export function ButtonLink({ look = 'link', ...rest }: ButtonLinkProps) {
  return <Link className={styles[look]} {...rest} />
}

interface IconButtonProps extends NativeProps {
  icon: IconName
  label: string
}

/** Un botón que solo muestra un dibujo. `label` es lo que anuncia un lector de pantalla. */
export function IconButton({ icon, label, type = 'button', ...rest }: IconButtonProps) {
  return (
    <button type={type} className={styles.icon} aria-label={label} {...rest}>
      <Icon name={icon} />
    </button>
  )
}
