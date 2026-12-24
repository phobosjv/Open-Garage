import styles from './KeyTag.module.css'

/** La etiqueta de un llavero. Siempre lleva el nombre de un coche del taller, o el de la aplicación. */
export function KeyTag({
  children,
  size = 'normal',
}: {
  children: string
  size?: 'normal' | 'big'
}) {
  return (
    <span className={size === 'big' ? `${styles.tag} ${styles.big}` : styles.tag}>
      <span className={styles.name}>{children}</span>
    </span>
  )
}
